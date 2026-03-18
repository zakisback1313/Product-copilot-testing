"""
COMP-05: Google Drive Connector
Fetches documents from configured Google Drive folders as RawDocument.
Implements STR-005: Configure Google Drive data source connections.
"""
import io
import os
import uuid
from datetime import datetime, timezone

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload
from google.oauth2 import service_account
from pdfminer.high_level import extract_text_to_fp
from pdfminer.layout import LAParams

from db.base import get_session
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult
from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, SourceType

logger = get_logger("connectors.gdrive")

# Only these MIME types are ingested (BR-017)
SUPPORTED_MIME_TYPES = frozenset([
    "application/vnd.google-apps.document",
    "application/vnd.google-apps.presentation",
    "application/pdf",
])

_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


class GoogleDriveConnector(BaseConnector):
    """Fetches Google Drive documents using service account authentication."""

    def __init__(self, engine) -> None:
        super().__init__(engine)
        self._service = None

    @property
    def source_name(self) -> str:
        return "GOOGLE_DRIVE"

    def _folder_ids(self) -> list[str]:
        raw = os.environ.get("GOOGLE_DRIVE_FOLDER_IDS", "")
        return [f.strip() for f in raw.split(",") if f.strip()]

    def _get_service(self):
        """Build the Google Drive service client (lazy, cached)."""
        if self._service is None:
            key_path = os.environ["GOOGLE_SERVICE_ACCOUNT_KEY_PATH"]
            credentials = service_account.Credentials.from_service_account_file(
                key_path, scopes=_SCOPES
            )
            self._service = build("drive", "v3", credentials=credentials, cache_discovery=False)
        return self._service

    def run(self, since: datetime | None) -> ConnectorResult:
        result = ConnectorResult(source_name=self.source_name)
        access_denied_count = 0

        try:
            service = self._get_service()
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "connection"
            result.error_message = f"Google Drive auth failed: {type(exc).__name__}"
            logger.error("Google Drive service init failed: %s", exc)
            return result

        folder_ids = self._folder_ids()
        if not folder_ids:
            logger.warning("GOOGLE_DRIVE_FOLDER_IDS is empty — nothing to ingest")
            result.status = "SUCCESS"
            return result

        try:
            with get_session() as session:
                for folder_id in folder_ids:
                    files = self._list_files(service, folder_id)
                    for file in files:
                        mime_type = file.get("mimeType", "")

                        # Skip unsupported MIME types (BR-017)
                        if mime_type not in SUPPORTED_MIME_TYPES:
                            logger.debug(
                                "Skipping file %s — unsupported MIME type %s",
                                file.get("name"), mime_type,
                            )
                            continue

                        # Incremental skip by modifiedTime
                        modified_str = file.get("modifiedTime", "")
                        modified_dt = self._parse_dt(modified_str)
                        if since and modified_dt < since:
                            logger.debug("Skipping file %s — not modified since %s", file.get("name"), since)
                            continue

                        # Fetch and normalize (BR-018: skip on HTTP 403)
                        try:
                            content_text = self._export_doc(service, file["id"], mime_type)
                        except HttpError as exc:
                            if exc.resp.status == 403:
                                logger.warning(
                                    "Access denied to file '%s' (id=%s) — skipping (BR-018)",
                                    file.get("name"), file["id"],
                                )
                                access_denied_count += 1
                                continue
                            raise ConnectorError(
                                f"Google Drive export failed for {file.get('name')}: {exc}",
                                stage="fetch",
                            ) from exc

                        doc = self._normalize_file(file, content_text)
                        result.records_fetched += 1
                        if self._upsert_document(session, doc):
                            result.new_record_ids.append(str(doc.id))
                        result.records_upserted += 1

            # PARTIAL if access was denied for some files but others succeeded (BR-018)
            if access_denied_count > 0 and result.records_upserted > 0:
                result.status = "PARTIAL"
            elif access_denied_count > 0 and result.records_upserted == 0:
                result.status = "FAILED"
                result.error_stage = "fetch"
                result.error_message = f"Access denied for all {access_denied_count} files"
            else:
                result.status = "SUCCESS"

            logger.info(
                "Google Drive complete — fetched %d, upserted %d, access_denied %d",
                result.records_fetched, result.records_upserted, access_denied_count,
            )
        except ConnectorError as exc:
            result.status = "FAILED"
            result.error_stage = exc.stage
            result.error_message = str(exc)
            logger.error("Google Drive connector failed: %s", exc)
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "fetch"
            result.error_message = f"Unexpected error: {type(exc).__name__}"
            logger.error("Google Drive connector unexpected error: %s", exc)

        return result

    def _list_files(self, service, folder_id: str) -> list[dict]:
        """List all files in a Drive folder."""
        files = []
        page_token = None
        query = f"'{folder_id}' in parents and trashed = false"

        while True:
            params = {
                "q": query,
                "fields": "nextPageToken, files(id, name, mimeType, modifiedTime, webViewLink, owners)",
                "pageSize": 100,
            }
            if page_token:
                params["pageToken"] = page_token

            try:
                response = service.files().list(**params).execute()
            except Exception as exc:
                raise ConnectorError(
                    f"Google Drive list failed for folder {folder_id}: {exc}", stage="fetch"
                ) from exc

            files.extend(response.get("files", []))
            page_token = response.get("nextPageToken")
            if not page_token:
                break

        return files

    def _export_doc(self, service, file_id: str, mime_type: str) -> str:
        """Export a Drive file to plain text."""
        if mime_type == "application/vnd.google-apps.document":
            export_mime = "text/plain"
            request = service.files().export_media(fileId=file_id, mimeType=export_mime)
        elif mime_type == "application/vnd.google-apps.presentation":
            export_mime = "text/plain"
            request = service.files().export_media(fileId=file_id, mimeType=export_mime)
        elif mime_type == "application/pdf":
            request = service.files().get_media(fileId=file_id)
        else:
            return ""

        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

        buffer.seek(0)
        if mime_type == "application/pdf":
            text = self._extract_pdf_text(buffer)
        else:
            text = buffer.read().decode("utf-8", errors="replace")

        return self.truncate_content(text)

    @staticmethod
    def _extract_pdf_text(pdf_buffer: io.BytesIO) -> str:
        """Extract plain text from PDF using pdfminer.six."""
        output = io.StringIO()
        try:
            extract_text_to_fp(pdf_buffer, output, laparams=LAParams(), output_type="text", codec="utf-8")
            return output.getvalue()
        except Exception as exc:
            logger.warning("PDF text extraction failed: %s", exc)
            return ""

    def _normalize_file(self, file: dict, content_text: str) -> RawDocument:
        """Convert Drive file metadata + content to RawDocument."""
        owners = file.get("owners", [])
        author = owners[0].get("displayName") if owners else None
        return RawDocument(
            id=uuid.uuid4(),
            doc_id=file["id"],
            source_type=SourceType.GOOGLE_DRIVE,
            title=file.get("name", ""),
            content_text=content_text,
            source_url=file.get("webViewLink"),
            author=author,
            last_modified=self._parse_dt(file.get("modifiedTime")),
            version=file.get("modifiedTime"),
            metadata_={"mime_type": file.get("mimeType")},
        )

    @staticmethod
    def _parse_dt(value: str | None) -> datetime:
        if not value:
            return datetime.now(timezone.utc)
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
        except (ValueError, AttributeError):
            return datetime.now(timezone.utc)
