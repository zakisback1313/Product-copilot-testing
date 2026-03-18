"""
COMP-04: Confluence Connector
Fetches configured Confluence pages as RawDocument.
Implements STR-004: Configure Confluence data source connections.
"""
import os
import uuid
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from db.base import get_session
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult
from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, SourceType

logger = get_logger("connectors.confluence")


class ConfluenceConnector(BaseConnector):
    """Fetches specific Confluence pages by ID with version-skip optimization."""

    @property
    def source_name(self) -> str:
        return "CONFLUENCE"

    def _base_url(self) -> str:
        return os.environ["CONFLUENCE_BASE_URL"].rstrip("/")

    def _auth(self) -> tuple[str, str]:
        return (os.environ["CONFLUENCE_USER_EMAIL"], os.environ["CONFLUENCE_API_TOKEN"])

    def _page_ids(self) -> list[str]:
        raw = os.environ.get("CONFLUENCE_PAGE_IDS", "")
        return [p.strip() for p in raw.split(",") if p.strip()]

    def run(self, since: datetime | None) -> ConnectorResult:
        result = ConnectorResult(source_name=self.source_name)
        page_ids = self._page_ids()

        if not page_ids:
            logger.warning("CONFLUENCE_PAGE_IDS is empty — nothing to ingest")
            result.status = "SUCCESS"
            return result

        skipped = 0
        try:
            with get_session() as session:
                for page_id in page_ids:
                    doc = self._fetch_page(page_id, session)
                    if doc is None:
                        skipped += 1
                        continue
                    result.records_fetched += 1
                    if self._upsert_document(session, doc):
                        result.new_record_ids.append(str(doc.id))
                    result.records_upserted += 1

            logger.info(
                "Confluence complete — fetched %d, skipped (version unchanged) %d",
                result.records_fetched, skipped,
            )
            result.status = "SUCCESS"
        except ConnectorError as exc:
            result.status = "FAILED"
            result.error_stage = exc.stage
            result.error_message = str(exc)
            logger.error("Confluence connector failed at stage '%s': %s", exc.stage, exc)
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "fetch"
            result.error_message = f"Unexpected error: {type(exc).__name__}"
            logger.error("Confluence connector unexpected error: %s", exc)

        return result

    def _fetch_page(self, page_id: str, session) -> RawDocument | None:
        """
        Fetch a single Confluence page. Returns None if version is unchanged (BR-016).
        """
        url = f"{self._base_url()}/wiki/rest/api/content/{page_id}"
        params = {"expand": "version,body.storage,metadata.labels,history.lastUpdated"}

        try:
            response = self._get_with_retry(url, auth=self._auth(), params=params)
        except Exception as exc:
            raise ConnectorError(
                f"Confluence page {page_id} fetch failed: {exc}", stage="fetch"
            ) from exc

        if not response.ok:
            raise ConnectorError(
                f"Confluence API error {response.status_code} for page {page_id}", stage="fetch"
            )

        data = response.json()
        current_version = str(data.get("version", {}).get("number", ""))

        # Version-skip: if stored version matches, skip re-ingestion (BR-016)
        from ingestion.models import RawDocument as RawDocModel
        existing = (
            session.query(RawDocModel)
            .filter_by(doc_id=page_id, source_type=SourceType.CONFLUENCE)
            .first()
        )
        if existing and existing.version == current_version:
            logger.debug("Confluence page %s version %s unchanged — skipping", page_id, current_version)
            return None

        # Extract content
        storage_value = data.get("body", {}).get("storage", {}).get("value", "")
        content_text = self.truncate_content(self._convert_storage_to_text(storage_value))

        last_updated = data.get("history", {}).get("lastUpdated", {})
        modified_str = last_updated.get("when") or data.get("version", {}).get("when", "")
        last_modified = self._parse_dt(modified_str)

        author_obj = last_updated.get("by") or {}
        author = author_obj.get("displayName")

        space_key = data.get("space", {}).get("key", "")
        base_url = self._base_url()

        return RawDocument(
            id=uuid.uuid4(),
            doc_id=page_id,
            source_type=SourceType.CONFLUENCE,
            title=data.get("title", ""),
            content_text=content_text,
            source_url=f"{base_url}/wiki{data.get('_links', {}).get('webui', '')}",
            author=author,
            last_modified=last_modified,
            version=current_version,
            metadata_={"space_key": space_key, "page_id": page_id},
        )

    @staticmethod
    def _convert_storage_to_text(html_content: str) -> str:
        """Convert Confluence storage format (HTML-like) to plain text using BeautifulSoup."""
        if not html_content:
            return ""
        soup = BeautifulSoup(html_content, "lxml")
        # Preserve paragraph structure
        for tag in soup.find_all(["p", "h1", "h2", "h3", "h4", "li"]):
            tag.insert_after("\n")
        return soup.get_text(separator=" ", strip=True)

    @staticmethod
    def _parse_dt(value: str | None) -> datetime:
        if not value:
            return datetime.now(timezone.utc)
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
        except (ValueError, AttributeError):
            return datetime.now(timezone.utc)
