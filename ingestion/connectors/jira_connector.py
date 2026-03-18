"""
COMP-01: JIRA Connector
Fetches JSD tickets (RawSignal) and IPD ideas (RawDocument) from JIRA REST API v3.
Implements STR-001: Configure JIRA data source connection.
"""
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any

import requests

from db.base import get_session
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult
from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, RawSignal, SourceType

logger = get_logger("connectors.jira")

_PAGE_SIZE = 100


class JIRAConnector(BaseConnector):
    """Fetches JIRA JSD tickets and IPD product ideas."""

    @property
    def source_name(self) -> str:
        return "JIRA"

    def _get_auth(self) -> tuple[str, str]:
        email = os.environ["JIRA_USER_EMAIL"]
        token = os.environ["JIRA_API_TOKEN"]
        return (email, token)

    def _base_url(self) -> str:
        return os.environ["JIRA_BASE_URL"].rstrip("/")

    def _jsd_project(self) -> str:
        return os.environ["JIRA_JSD_PROJECT"]

    def _ipd_project(self) -> str:
        return os.environ["JIRA_IPD_PROJECT"]

    def run(self, since: datetime | None) -> ConnectorResult:
        result = ConnectorResult(source_name=self.source_name)
        try:
            signals = self._fetch_jsd_tickets(since)
            documents = self._fetch_ideas(since)

            result.records_fetched = len(signals) + len(documents)

            with get_session() as session:
                new_count = 0
                for sig in signals:
                    if self._upsert_signal(session, sig):
                        new_count += 1
                        result.new_record_ids.append(str(sig.id))
                for doc in documents:
                    if self._upsert_document(session, doc):
                        new_count += 1
                        result.new_record_ids.append(str(doc.id))
                result.records_upserted = len(signals) + len(documents)

            logger.info(
                "JIRA complete — fetched %d, upserted %d, new %d",
                result.records_fetched, result.records_upserted, new_count,
            )
            result.status = "SUCCESS"
        except ConnectorError as exc:
            result.status = "FAILED"
            result.error_stage = exc.stage
            result.error_message = str(exc)
            logger.error("JIRA connector failed at stage '%s': %s", exc.stage, exc)
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "fetch"
            result.error_message = f"Unexpected error: {type(exc).__name__}"
            logger.error("JIRA connector unexpected error: %s", exc)

        return result

    def _fetch_jsd_tickets(self, since: datetime | None) -> list[RawSignal]:
        """Fetch JSD tickets, optionally incremental. Returns list of RawSignal."""
        jql = f"project={self._jsd_project()}"
        if since:
            since_str = since.strftime("%Y-%m-%d %H:%M")
            jql += f' AND updated >= "{since_str}"'
        jql += " ORDER BY updated ASC"

        logger.info("JIRA JSD fetch — JQL: %s", jql)
        issues = self._paginate_issues(jql)
        logger.info("JIRA JSD fetched %d tickets", len(issues))

        return [self._normalize_ticket(issue) for issue in issues]

    def _fetch_ideas(self, since: datetime | None) -> list[RawDocument]:
        """Fetch IPD ideas, optionally incremental. Returns list of RawDocument."""
        jql = f"project={self._ipd_project()}"
        if since:
            since_str = since.strftime("%Y-%m-%d %H:%M")
            jql += f' AND updated >= "{since_str}"'
        jql += " ORDER BY updated ASC"

        logger.info("JIRA IPD fetch — JQL: %s", jql)
        issues = self._paginate_issues(jql)
        logger.info("JIRA IPD fetched %d ideas", len(issues))

        return [self._normalize_idea(issue) for issue in issues]

    def _paginate_issues(self, jql: str) -> list[dict]:
        """Paginate JIRA search API until all results are fetched (BR-010)."""
        issues: list[dict] = []
        start_at = 0
        auth = self._get_auth()
        base_url = self._base_url()

        while True:
            params = {
                "jql": jql,
                "startAt": start_at,
                "maxResults": _PAGE_SIZE,
                "fields": "summary,description,status,priority,issuetype,created,updated,reporter,comment",
            }
            try:
                response = self._get_with_retry(
                    f"{base_url}/rest/api/3/search",
                    auth=auth,
                    params=params,
                )
            except Exception as exc:
                raise ConnectorError(f"JIRA search failed: {exc}", stage="fetch") from exc

            # Handle 429 rate limit before tenacity sees it (BR-011)
            if response.status_code == 429:
                self._handle_rate_limit(response)
                continue

            if not response.ok:
                raise ConnectorError(
                    f"JIRA API error {response.status_code}", stage="fetch"
                )

            data = response.json()
            page_issues: list = data.get("issues", [])
            issues.extend(page_issues)

            if len(page_issues) < _PAGE_SIZE:
                break
            start_at += len(page_issues)

        return issues

    def _handle_rate_limit(self, response: requests.Response, attempt: int = 0) -> None:
        """Exponential backoff on HTTP 429 (BR-011)."""
        wait = min(2 ** attempt, 32)
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                wait = min(int(retry_after), 32)
            except ValueError:
                pass
        logger.warning("JIRA rate limited. Waiting %ds before retry.", wait)
        time.sleep(wait)

    def _normalize_ticket(self, issue: dict[str, Any]) -> RawSignal:
        """Convert JIRA JSD issue to RawSignal."""
        fields = issue.get("fields", {})
        summary = fields.get("summary", "")
        description = self._extract_text(fields.get("description"))
        raw_text = f"{summary}\n{description}".strip()

        return RawSignal(
            id=uuid.uuid4(),
            source_id=issue["key"],
            source_type=SourceType.JIRA_JSD,
            raw_text=raw_text or summary,
            created_at=self._parse_dt(fields.get("created")),
            updated_at=self._parse_dt(fields.get("updated")),
        )

    def _normalize_idea(self, issue: dict[str, Any]) -> RawDocument:
        """Convert JIRA IPD issue to RawDocument."""
        fields = issue.get("fields", {})
        title = fields.get("summary", "")
        description = self._extract_text(fields.get("description"))
        content_text = self.truncate_content(f"{title}\n{description}".strip())
        base_url = self._base_url()

        return RawDocument(
            id=uuid.uuid4(),
            doc_id=issue["key"],
            source_type=SourceType.JIRA_IPD,
            title=title,
            content_text=content_text,
            source_url=f"{base_url}/browse/{issue['key']}",
            author=fields.get("reporter", {}).get("displayName") if fields.get("reporter") else None,
            last_modified=self._parse_dt(fields.get("updated")),
            version=str(fields.get("updated", "")),
            metadata_={"status": fields.get("status", {}).get("name"), "priority": fields.get("priority", {}).get("name")},
        )

    @staticmethod
    def _extract_text(adf: Any) -> str:
        """Extract plain text from Atlassian Document Format (ADF) JSON."""
        if not adf:
            return ""
        if isinstance(adf, str):
            return adf
        if isinstance(adf, dict):
            texts = []
            if adf.get("type") == "text":
                texts.append(adf.get("text", ""))
            for child in adf.get("content", []):
                texts.append(JIRAConnector._extract_text(child))
            return " ".join(t for t in texts if t)
        return ""

    @staticmethod
    def _parse_dt(value: str | None) -> datetime:
        """Parse ISO 8601 datetime string to UTC datetime."""
        if not value:
            return datetime.now(timezone.utc)
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt.astimezone(timezone.utc)
        except (ValueError, AttributeError):
            return datetime.now(timezone.utc)
