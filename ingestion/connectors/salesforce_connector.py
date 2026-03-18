"""
COMP-02: Salesforce Connector
Fetches Closed-Lost opportunities from Salesforce REST API via OAuth2.
Implements STR-002: Configure Salesforce data source connection.
"""
import csv
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import requests
from simple_salesforce import Salesforce, SalesforceAuthenticationFailed

from db.base import get_session
from ingestion.connectors.base_connector import BaseConnector, ConnectorError, ConnectorResult
from ingestion.logging_config import get_logger
from ingestion.models import RawSignal, SourceType

logger = get_logger("connectors.salesforce")

_CROSSWALK_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "customer_identity_map.csv"
)


class SalesforceConnector(BaseConnector):
    """Fetches Salesforce Closed-Lost opportunities with customer identity enrichment."""

    def __init__(self, engine) -> None:
        super().__init__(engine)
        self._sf_client: Salesforce | None = None
        self._identity_map: dict[str, dict] = {}
        self._identity_name_map: dict[str, dict] = {}
        self._load_identity_map()

    @property
    def source_name(self) -> str:
        return "SALESFORCE"

    def _load_identity_map(self) -> None:
        """Load customer identity crosswalk CSV at startup (BR-026)."""
        if not os.path.exists(_CROSSWALK_PATH):
            logger.warning("Customer identity map not found at %s", _CROSSWALK_PATH)
            return
        with open(_CROSSWALK_PATH, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                self._identity_map[row["sf_account_id"]] = row
                self._identity_name_map[row["sf_account_name"].lower()] = row
        logger.info("Loaded %d customer identity map entries", len(self._identity_map))

    def _authenticate(self) -> Salesforce:
        """Authenticate via OAuth2 client credentials. Token stored in memory only (BR-012)."""
        try:
            sf = Salesforce(
                instance_url=os.environ["SF_INSTANCE_URL"],
                consumer_key=os.environ["SF_CLIENT_ID"],
                consumer_secret=os.environ["SF_CLIENT_SECRET"],
                version="57.0",
            )
            logger.info("Salesforce authenticated successfully")
            return sf
        except SalesforceAuthenticationFailed as exc:
            raise ConnectorError(f"Salesforce auth failed: {exc}", stage="connection") from exc

    def _get_sf_client(self) -> Salesforce:
        """Return cached SF client, re-authenticating if needed."""
        if self._sf_client is None:
            self._sf_client = self._authenticate()
        return self._sf_client

    def run(self, since: datetime | None) -> ConnectorResult:
        result = ConnectorResult(source_name=self.source_name)
        try:
            signals = self._fetch_closed_lost_opportunities(since)
            result.records_fetched = len(signals)

            with get_session() as session:
                new_count = 0
                for sig in signals:
                    if self._upsert_signal(session, sig):
                        new_count += 1
                        result.new_record_ids.append(str(sig.id))
                result.records_upserted = len(signals)

            logger.info(
                "Salesforce complete — fetched %d, upserted %d, new %d",
                result.records_fetched, result.records_upserted, new_count,
            )
            result.status = "SUCCESS"
        except ConnectorError as exc:
            result.status = "FAILED"
            result.error_stage = exc.stage
            result.error_message = str(exc)
            logger.error("Salesforce connector failed at stage '%s': %s", exc.stage, exc)
        except Exception as exc:
            result.status = "FAILED"
            result.error_stage = "fetch"
            result.error_message = f"Unexpected error: {type(exc).__name__}"
            logger.error("Salesforce connector unexpected error: %s", exc)

        return result

    def _fetch_closed_lost_opportunities(self, since: datetime | None) -> list[RawSignal]:
        """Fetch Closed-Lost opportunities, optionally incremental."""
        soql = (
            "SELECT Id, Name, StageName, CloseDate, Amount, AccountId, AccountName, "
            "Description, Reason__c, Product__c "
            "FROM Opportunity "
            "WHERE StageName = 'Closed Lost'"
        )
        if since:
            soql += f" AND LastModifiedDate >= {since.strftime('%Y-%m-%dT%H:%M:%SZ')}"

        logger.info("Salesforce SOQL: %s", soql[:200])

        try:
            sf = self._get_sf_client()
            records = self._query_all(sf, soql)
        except ConnectorError:
            raise
        except Exception as exc:
            # Attempt token refresh on auth error (BR-013)
            if "401" in str(exc) or "INVALID_SESSION_ID" in str(exc):
                logger.warning("Salesforce session expired — re-authenticating")
                self._sf_client = None
                try:
                    sf = self._get_sf_client()
                    records = self._query_all(sf, soql)
                except Exception as exc2:
                    raise ConnectorError(
                        f"Salesforce re-auth failed: {exc2}", stage="connection"
                    ) from exc2
            else:
                raise ConnectorError(f"Salesforce query failed: {exc}", stage="fetch") from exc

        logger.info("Salesforce fetched %d opportunities", len(records))
        return [self._normalize_opportunity(r) for r in records]

    def _query_all(self, sf: Salesforce, soql: str) -> list[dict]:
        """Execute SOQL query and paginate all results via nextRecordsUrl."""
        result = sf.query(soql)
        records: list = list(result["records"])
        while not result.get("done", True):
            result = sf.query_more(result["nextRecordsUrl"], identifier_is_url=True)
            records.extend(result["records"])
        return records

    def _normalize_opportunity(self, record: dict[str, Any]) -> RawSignal:
        """Convert Salesforce opportunity to RawSignal with identity map enrichment."""
        account_id = record.get("AccountId", "")
        account_name = record.get("AccountName", "")
        meta = self._apply_identity_map(account_id, account_name)

        description = record.get("Description") or ""
        reason = record.get("Reason__c") or ""
        raw_text = f"{record.get('Name', '')}\n{description}\nLost Reason: {reason}".strip()

        now = datetime.now(timezone.utc)
        close_date_str = record.get("CloseDate")
        close_dt = datetime.fromisoformat(close_date_str).replace(tzinfo=timezone.utc) if close_date_str else now

        return RawSignal(
            id=uuid.uuid4(),
            source_id=record["Id"],
            source_type=SourceType.SALESFORCE,
            raw_text=raw_text,
            created_at=close_dt,
            updated_at=now,
            metadata_=meta,
        )

    def _apply_identity_map(self, sf_account_id: str, sf_account_name: str) -> dict:
        """Map Salesforce account to JSD customer (BR-027, BR-028)."""
        # 1) Exact match on account ID
        if sf_account_id and sf_account_id in self._identity_map:
            entry = self._identity_map[sf_account_id]
            confidence = float(entry.get("confidence_score", 1.0))
            return {
                "jsd_customer_id": entry["jsd_customer_id"],
                "jsd_match_status": "matched",
                "jsd_match_confidence": "low" if confidence < 0.5 else "high",
                "sf_account_id": sf_account_id,
            }
        # 2) Case-insensitive name match
        name_key = sf_account_name.lower()
        if name_key and name_key in self._identity_name_map:
            entry = self._identity_name_map[name_key]
            confidence = float(entry.get("confidence_score", 0.8))
            return {
                "jsd_customer_id": entry["jsd_customer_id"],
                "jsd_match_status": "matched_by_name",
                "jsd_match_confidence": "low" if confidence < 0.5 else "high",
                "sf_account_id": sf_account_id,
            }
        # 3) No match
        return {"jsd_match_status": "unmatched", "sf_account_id": sf_account_id}
