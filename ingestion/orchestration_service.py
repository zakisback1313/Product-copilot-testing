"""
SVC-01: IngestionOrchestrationService
Runs all connectors sequentially, manages freshness, rate-limits, and stale alerts.
Implements STR-026 (manual trigger) and STR-027 (stale alerts).
Calls EnrichmentService after each successful connector run (BR-ENC-001).
"""
import uuid
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy.engine import Engine

from db.base import get_session
from ingestion.alert import AlertWebhookService
from ingestion.connectors.base_connector import ConnectorResult
from ingestion.connectors.confluence_connector import ConfluenceConnector
from ingestion.connectors.gdrive_connector import GoogleDriveConnector
from ingestion.connectors.jira_connector import JIRAConnector
from ingestion.connectors.klas_connector import KLASConnector
from ingestion.connectors.salesforce_connector import SalesforceConnector
from ingestion.lock import IngestionLockManager
from ingestion.logging_config import get_logger
from ingestion.models import FreshnessStatus, IngestionRun, IngestionStatus, RunType, SourceFreshness

if TYPE_CHECKING:
    from enrichment.enrichment_service import EnrichmentService

logger = get_logger("orchestration")

_STALE_THRESHOLD_HOURS = 24
_RATE_LIMIT_MINUTES = 10


class RateLimitError(Exception):
    """Raised when a manual refresh is attempted within the rate-limit window."""
    pass


class IngestionOrchestrationService:
    """Orchestrates all ingestion connectors with locking, monitoring, and alerting."""

    def __init__(
        self,
        engine: Engine,
        enrichment_service: "EnrichmentService | None" = None,
    ) -> None:
        self._engine = engine
        self._enrichment_service = enrichment_service
        self._lock_manager = IngestionLockManager(engine)
        self._alert_service = AlertWebhookService()
        self._connectors = [
            JIRAConnector(engine),
            SalesforceConnector(engine),
            KLASConnector(engine),
            ConfluenceConnector(engine),
            GoogleDriveConnector(engine),
        ]

    def run_all(self, run_type: RunType = RunType.SCHEDULED) -> list[ConnectorResult]:
        """
        Run all connectors sequentially.
        Protected by advisory lock (DP-04). Tracks duration (DP-08).
        """
        from ingestion.monitoring import RunDurationMonitor
        monitor = RunDurationMonitor()
        results: list[ConnectorResult] = []

        with self._lock_manager.acquire() as acquired:
            if not acquired:
                logger.warning("run_all skipped — pipeline lock not acquired")
                return results

            with monitor.track_pipeline():
                for connector in self._connectors:
                    with monitor.track_connector(connector.source_name):
                        result = self._run_connector(connector, run_type)
                        results.append(result)

        return results

    def run_source(self, source_name: str) -> ConnectorResult:
        """
        Manually trigger a single connector (STR-026).
        Rate-limited to 1 trigger per source per 10 minutes (BR-024).
        Rejects if a run is already RUNNING for this source (BR-025).
        """
        if self._is_rate_limited(source_name):
            raise RateLimitError(
                f"Rate limit: source {source_name} was manually triggered within the last "
                f"{_RATE_LIMIT_MINUTES} minutes."
            )

        connector = self._get_connector(source_name)
        if connector is None:
            raise ValueError(f"Unknown source: {source_name}")

        return self._run_connector(connector, RunType.MANUAL)

    def _run_connector(self, connector, run_type: RunType) -> ConnectorResult:
        """Run a single connector, recording IngestionRun and updating SourceFreshness."""
        source_name = connector.source_name
        run_id = uuid.uuid4()
        started_at = datetime.now(timezone.utc)

        # Check for concurrent run (BR-025)
        if self._is_already_running(source_name):
            logger.warning("Source %s already RUNNING — skipping", source_name)
            return ConnectorResult(
                source_name=source_name,
                status="FAILED",
                error_stage="orchestration",
                error_message="Skipped — concurrent run already in progress",
            )

        self._create_ingestion_run(run_id, source_name, run_type, started_at)

        # Get last_run_at for incremental fetch (BR-006/BR-007)
        since = self._get_last_run_at(source_name)
        logger.info(
            "Starting connector %s (run_id=%s, since=%s, run_type=%s)",
            source_name, run_id, since, run_type.value,
        )

        try:
            result = connector.run(since)
        except Exception as exc:
            result = ConnectorResult(
                source_name=source_name,
                status="FAILED",
                error_stage="fetch",
                error_message=f"Unhandled exception: {type(exc).__name__}",
            )
            logger.error("Connector %s raised unhandled exception: %s", source_name, exc)

        completed_at = datetime.now(timezone.utc)
        self._complete_ingestion_run(run_id, result, started_at, completed_at)
        self._update_source_freshness(source_name, result.status, started_at, completed_at)

        # Trigger enrichment for newly ingested signals (BR-ENC-001)
        if (
            result.status in ("SUCCESS", "PARTIAL")
            and result.new_record_ids
            and self._enrichment_service is not None
        ):
            try:
                self._enrichment_service.enrich_signals(
                    result.new_record_ids,
                    source_name=source_name,
                )
            except Exception as exc:
                # BR-ENC-003: EnrichmentService unavailable → log WARNING and continue
                logger.warning(
                    "EnrichmentService unavailable for %s: %s — unenriched signals will be retried",
                    source_name,
                    f"{type(exc).__name__}: {str(exc)[:200]}",
                )

        # Stale alert (BR-020, STR-027)
        if result.status == "FAILED" or self._is_stale(source_name):
            last_success = self._get_last_successful_run_at(source_name)
            self._alert_service.notify_stale(
                source_name=source_name,
                last_success_at=last_success,
                run_id=run_id,
                error_message=result.error_message,
            )

        return result

    # -------------------------------------------------------------------------
    # DB helpers
    # -------------------------------------------------------------------------

    def _create_ingestion_run(
        self, run_id: uuid.UUID, source_name: str, run_type: RunType, started_at: datetime
    ) -> None:
        with get_session() as session:
            run = IngestionRun(
                id=run_id,
                source_name=source_name,
                run_type=run_type,
                started_at=started_at,
                status=IngestionStatus.RUNNING,
            )
            session.add(run)

    def _complete_ingestion_run(
        self,
        run_id: uuid.UUID,
        result: ConnectorResult,
        started_at: datetime,
        completed_at: datetime,
    ) -> None:
        with get_session() as session:
            run = session.query(IngestionRun).filter_by(id=run_id).first()
            if run:
                run.completed_at = completed_at
                run.status = IngestionStatus(result.status)
                run.records_fetched = result.records_fetched
                run.records_upserted = result.records_upserted
                run.error_stage = result.error_stage
                run.error_message = result.error_message

    def _update_source_freshness(
        self, source_name: str, status: str, started_at: datetime, completed_at: datetime
    ) -> None:
        """Update SourceFreshness — only update last_run_at on SUCCESS/PARTIAL (BR-008)."""
        now = datetime.now(timezone.utc)
        with get_session() as session:
            freshness = session.query(SourceFreshness).filter_by(source_name=source_name).first()
            if not freshness:
                freshness = SourceFreshness(source_name=source_name)
                session.add(freshness)

            if status in ("SUCCESS", "PARTIAL"):
                freshness.last_run_at = started_at
                freshness.last_successful_run_at = completed_at

            stale = (
                freshness.last_successful_run_at is None
                or (now - freshness.last_successful_run_at) > timedelta(hours=_STALE_THRESHOLD_HOURS)
                or status == "FAILED"
            )
            freshness.is_stale = stale
            freshness.status = (
                FreshnessStatus.NEVER_RUN if freshness.last_successful_run_at is None
                else FreshnessStatus.STALE if stale
                else FreshnessStatus.FRESH
            )

    def _get_last_run_at(self, source_name: str) -> datetime | None:
        with get_session() as session:
            freshness = session.query(SourceFreshness).filter_by(source_name=source_name).first()
            return freshness.last_run_at if freshness else None

    def _get_last_successful_run_at(self, source_name: str) -> datetime | None:
        with get_session() as session:
            freshness = session.query(SourceFreshness).filter_by(source_name=source_name).first()
            return freshness.last_successful_run_at if freshness else None

    def _is_stale(self, source_name: str) -> bool:
        with get_session() as session:
            freshness = session.query(SourceFreshness).filter_by(source_name=source_name).first()
            return freshness.is_stale if freshness else True

    def _is_already_running(self, source_name: str) -> bool:
        """Check if a run is currently RUNNING for this source (BR-025)."""
        with get_session() as session:
            running = (
                session.query(IngestionRun)
                .filter_by(source_name=source_name, status=IngestionStatus.RUNNING)
                .first()
            )
            return running is not None

    def _is_rate_limited(self, source_name: str) -> bool:
        """Check if a manual trigger was issued within the last 10 minutes (BR-024)."""
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=_RATE_LIMIT_MINUTES)
        with get_session() as session:
            recent = (
                session.query(IngestionRun)
                .filter(
                    IngestionRun.source_name == source_name,
                    IngestionRun.run_type == RunType.MANUAL,
                    IngestionRun.started_at >= cutoff,
                )
                .first()
            )
            return recent is not None

    def _get_connector(self, source_name: str):
        for c in self._connectors:
            if c.source_name == source_name:
                return c
        return None

    def get_source_statuses(self) -> list[dict[str, Any]]:
        """Return current freshness status for all sources (used by CLI status command)."""
        with get_session() as session:
            rows = session.query(SourceFreshness).all()
            return [
                {
                    "source": r.source_name,
                    "status": r.status.value,
                    "is_stale": r.is_stale,
                    "last_run": r.last_run_at.isoformat() if r.last_run_at else "never",
                    "last_success": r.last_successful_run_at.isoformat()
                    if r.last_successful_run_at
                    else "never",
                }
                for r in rows
            ]
