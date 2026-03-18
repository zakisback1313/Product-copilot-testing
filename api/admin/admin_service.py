"""
COMP-19: AdminService — pipeline observability and manual control.

Provides five administrative operations:
  1. get_sources_status()   — per-source health from ingestion_runs + source_freshness
  2. trigger_refresh()      — manual ingestion trigger (rate-limited, in-memory)
  3. get_pipeline_metrics() — aggregated pipeline health
  4. get_review_queue()     — low-confidence signals awaiting human review
  5. submit_override()      — write a human classification override (BR-A05, BR-A06)
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
import sqlalchemy as sa

from api.admin.schemas import (
    AdminSourceStatus,
    ClassificationOverrideRequest,
    PipelineMetrics,
    RefreshResult,
    ReviewQueueItem,
)
from api.utils import get_logger
from db.base import get_session

logger = get_logger("api.admin.service")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CONFIGURED_SOURCES: list[str] = [
    "JIRA_JSD",
    "JIRA_IPD",
    "SALESFORCE",
    "KLAS",
    "CONFLUENCE",
    "GOOGLE_DRIVE",
]

_DISPLAY_NAMES: dict[str, str] = {
    "JIRA_JSD": "JIRA Service Desk",
    "JIRA_IPD": "JIRA Ideas & Product Decisions",
    "SALESFORCE": "Salesforce CRM",
    "KLAS": "KLAS Analyst Ratings",
    "CONFLUENCE": "Confluence Docs",
    "GOOGLE_DRIVE": "Google Drive",
}

# Rate-limit: 1 manual trigger per source per 10 minutes (BR-A01)
_RATE_LIMIT_SECONDS: int = 600


class AdminService:
    """
    Provides admin operations against the shared PostgreSQL DB and Milvus.
    All DB access via db.base.get_session(); no direct engine usage.
    """

    def __init__(self, milvus_client=None) -> None:
        """
        Parameters
        ----------
        milvus_client:
            Optional pymilvus Collection or client for vector-count queries.
            May be None if Milvus is unavailable at startup; metrics will
            show 0 for vector count in that case.
        """
        self._milvus = milvus_client
        self._ingestion_base_url: str = os.environ.get(
            "INGESTION_SERVICE_URL", "http://ingestion:8002"
        )
        # In-memory rate-limit store: {source_name: last_trigger_at} (NFR-A01)
        self._manual_trigger_times: dict[str, datetime] = {}

    # ------------------------------------------------------------------
    # Rate-limit helper
    # ------------------------------------------------------------------

    def _is_rate_limited(self, source_name: str) -> tuple[bool, int]:
        """
        Return (is_limited, seconds_remaining).
        Rate limit resets on container restart (in-memory, PoC acceptable).
        """
        last = self._manual_trigger_times.get(source_name)
        if last is None:
            return False, 0
        now = datetime.now(tz=timezone.utc)
        elapsed = (now - last).total_seconds()
        if elapsed < _RATE_LIMIT_SECONDS:
            return True, int(_RATE_LIMIT_SECONDS - elapsed)
        return False, 0

    # ------------------------------------------------------------------
    # 1. Sources status (BR-A02)
    # ------------------------------------------------------------------

    def get_sources_status(self) -> list[AdminSourceStatus]:
        """
        Query ingestion_runs + source_freshness to build per-source health.
        Failed sources appear first (BR-A02).
        """
        results: list[AdminSourceStatus] = []

        with get_session() as session:
            # Latest run per source from ingestion_runs
            subq = (
                session.execute(
                    sa.text(
                        """
                        SELECT DISTINCT ON (source_name)
                            source_name,
                            status        AS last_run_status,
                            completed_at  AS last_run_at,
                            record_count  AS last_run_record_count,
                            error_message
                        FROM ingestion_runs
                        ORDER BY source_name, completed_at DESC NULLS LAST
                        """
                    )
                )
                .mappings()
                .all()
            )

            run_map = {row["source_name"]: dict(row) for row in subq}

            # Freshness
            freshness_rows = session.execute(
                sa.text(
                    "SELECT source_name, last_refreshed_at, is_stale FROM source_freshness"
                )
            ).mappings().all()
            freshness_map = {row["source_name"]: dict(row) for row in freshness_rows}

        for source_name in CONFIGURED_SOURCES:
            run = run_map.get(source_name, {})
            fresh = freshness_map.get(source_name, {})
            error_msg = run.get("error_message")
            results.append(
                AdminSourceStatus(
                    source_name=source_name,
                    display_name=_DISPLAY_NAMES.get(source_name, source_name),
                    last_run_at=run.get("last_run_at"),
                    last_run_status=run.get("last_run_status"),
                    last_run_record_count=run.get("last_run_record_count") or 0,
                    freshness_timestamp=fresh.get("last_refreshed_at"),
                    is_stale=fresh.get("is_stale", False),
                    error_log_available=bool(error_msg),
                    error_summary=error_msg[:200] if error_msg else None,
                )
            )

        # Failed sources first (BR-A02)
        results.sort(
            key=lambda s: 0 if s.last_run_status == "FAILED" else 1
        )
        return results

    # ------------------------------------------------------------------
    # 2. Manual refresh trigger (BR-A01)
    # ------------------------------------------------------------------

    def trigger_refresh(self, source_name: str) -> RefreshResult:
        """
        POST to the ingestion service to trigger a manual run for source_name.

        Returns RefreshResult with status:
          "rate_limited"    — within 10-minute cooldown
          "already_running" — a run for this source is currently RUNNING in DB
          "triggered"       — request forwarded successfully
          "error"           — ingestion service returned non-2xx or network error
        """
        now = datetime.now(tz=timezone.utc)

        # Rate-limit check
        is_limited, secs_remaining = self._is_rate_limited(source_name)
        if is_limited:
            next_eligible = now + timedelta(seconds=secs_remaining)
            return RefreshResult(
                source_name=source_name,
                status="rate_limited",
                next_eligible_at=next_eligible,
                message=(
                    f"Rate limit active. Try again in {secs_remaining} seconds."
                ),
            )

        # Already-running check
        with get_session() as session:
            running_row = session.execute(
                sa.text(
                    """
                    SELECT id FROM ingestion_runs
                    WHERE source_name = :source AND status = 'RUNNING'
                    LIMIT 1
                    """
                ),
                {"source": source_name},
            ).fetchone()

        if running_row:
            return RefreshResult(
                source_name=source_name,
                status="already_running",
                message="A run for this source is already in progress.",
            )

        # Forward to ingestion service
        url = f"{self._ingestion_base_url}/trigger/{source_name}"
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(url)
            if resp.status_code >= 400:
                return RefreshResult(
                    source_name=source_name,
                    status="error",
                    message=f"Ingestion service returned HTTP {resp.status_code}.",
                )
        except Exception as exc:
            logger.error("trigger_refresh network error for %s: %s", source_name, exc)
            return RefreshResult(
                source_name=source_name,
                status="error",
                message=f"Could not reach ingestion service: {type(exc).__name__}",
            )

        self._manual_trigger_times[source_name] = now
        return RefreshResult(
            source_name=source_name,
            status="triggered",
            triggered_at=now,
            next_eligible_at=now + timedelta(seconds=_RATE_LIMIT_SECONDS),
            message="Refresh triggered successfully.",
        )

    # ------------------------------------------------------------------
    # 3. Pipeline metrics (BR-A03, BR-A04)
    # ------------------------------------------------------------------

    def get_pipeline_metrics(self) -> PipelineMetrics:
        """
        Aggregate pipeline health across all units.
        alert_level: "ok" (≥80%) | "warning" (60–79%) | "critical" (<60%) — BR-A04.
        """
        with get_session() as session:
            signal_count = session.execute(
                sa.text("SELECT COUNT(*) FROM ingested_signals")
            ).scalar() or 0

            document_count = session.execute(
                sa.text("SELECT COUNT(*) FROM ingested_documents")
            ).scalar() or 0

            # Enrichment success rate
            enrich_total = session.execute(
                sa.text(
                    "SELECT COUNT(*) FROM enrichment_status WHERE status != 'PENDING'"
                )
            ).scalar() or 0
            enrich_success = session.execute(
                sa.text(
                    "SELECT COUNT(*) FROM enrichment_status WHERE status = 'COMPLETE'"
                )
            ).scalar() or 0
            success_rate = (enrich_success / enrich_total * 100) if enrich_total else 0.0

            # Override count
            override_count = session.execute(
                sa.text(
                    "SELECT COUNT(*) FROM signal_classifications WHERE is_human_override = TRUE"
                )
            ).scalar() or 0

            # Avg ingestion run duration
            avg_duration = session.execute(
                sa.text(
                    """
                    SELECT AVG(EXTRACT(EPOCH FROM (completed_at - started_at)))
                    FROM ingestion_runs
                    WHERE status = 'SUCCESS' AND completed_at IS NOT NULL
                    """
                )
            ).scalar() or 0.0

            # Last ingestion run
            last_run = session.execute(
                sa.text(
                    "SELECT MAX(completed_at) FROM ingestion_runs WHERE status = 'SUCCESS'"
                )
            ).scalar()

            # Failed source count
            failed_count = session.execute(
                sa.text(
                    """
                    SELECT COUNT(DISTINCT source_name) FROM ingestion_runs
                    WHERE status = 'FAILED'
                    AND completed_at > NOW() - INTERVAL '24 hours'
                    """
                )
            ).scalar() or 0

            # Per-source record counts
            per_source_rows = session.execute(
                sa.text(
                    """
                    SELECT source_type, COUNT(*) AS cnt
                    FROM ingested_signals
                    GROUP BY source_type
                    """
                )
            ).mappings().all()
            per_source = {r["source_type"]: r["cnt"] for r in per_source_rows}

        # Milvus vector count
        vector_count = 0
        if self._milvus is not None:
            try:
                vector_count = self._milvus.num_entities
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not get Milvus vector count: %s", exc)

        # Alert level (BR-A04)
        if success_rate < 60:
            alert_level = "critical"
        elif success_rate < 80:
            alert_level = "warning"
        else:
            alert_level = "ok"

        return PipelineMetrics(
            total_signals_ingested=signal_count,
            total_documents_ingested=document_count,
            enrichment_success_rate_pct=round(success_rate, 1),
            milvus_vector_count=vector_count,
            avg_ingestion_run_duration_sec=round(float(avg_duration), 1),
            last_ingestion_run_at=last_run,
            failed_sources_count=int(failed_count),
            classification_override_count=int(override_count),
            per_source_record_counts=per_source,
            alert_level=alert_level,
        )

    # ------------------------------------------------------------------
    # 4. Review queue
    # ------------------------------------------------------------------

    def get_review_queue(self) -> list[ReviewQueueItem]:
        """
        Return up to 50 signals with confidence < 0.7 and no human override.
        """
        with get_session() as session:
            rows = session.execute(
                sa.text(
                    """
                    SELECT
                        sc.signal_id::text,
                        s.source_id,
                        s.source_type,
                        s.raw_text,
                        sc.signal_type   AS current_label,
                        sc.confidence_score,
                        sc.created_at    AS flagged_at,
                        sc.is_human_override AS has_human_override
                    FROM signal_classifications sc
                    JOIN ingested_signals s ON s.id = sc.signal_id
                    WHERE sc.confidence_score < 0.7
                      AND sc.is_human_override = FALSE
                    ORDER BY sc.confidence_score ASC
                    LIMIT 50
                    """
                )
            ).mappings().all()

        return [
            ReviewQueueItem(
                signal_id=row["signal_id"],
                source_id=str(row["source_id"]),
                source_type=row["source_type"],
                raw_text=(row["raw_text"] or "")[:500],
                current_label=row["current_label"],
                confidence_score=float(row["confidence_score"]),
                flagged_at=row["flagged_at"],
                has_human_override=row["has_human_override"],
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # 5. Classification override (BR-A05, BR-A06)
    # ------------------------------------------------------------------

    _VALID_LABELS = frozenset({"BUG", "ENHANCEMENT", "SUPPORT", "OTHER"})

    def submit_override(
        self, signal_id: str, request: ClassificationOverrideRequest
    ) -> None:
        """
        Write or update a human classification override.

        Raises
        ------
        ValueError
            If new_label is not a valid SignalType value (BR-A06).
        LookupError
            If signal_id does not exist in signal_classifications.
        """
        if request.new_label.upper() not in self._VALID_LABELS:
            raise ValueError(
                f"Invalid label '{request.new_label}'. "
                f"Valid values: {sorted(self._VALID_LABELS)}"
            )

        with get_session() as session:
            existing = session.execute(
                sa.text(
                    "SELECT signal_id FROM signal_classifications WHERE signal_id = :sid LIMIT 1"
                ),
                {"sid": signal_id},
            ).fetchone()

            if existing is None:
                raise LookupError(f"Signal '{signal_id}' not found in classifications.")

            session.execute(
                sa.text(
                    """
                    UPDATE signal_classifications
                    SET signal_type        = :label,
                        confidence_score   = 1.0,
                        is_human_override  = TRUE,
                        updated_at         = NOW()
                    WHERE signal_id = :sid
                    """
                ),
                {"label": request.new_label.upper(), "sid": signal_id},
            )

        logger.info(
            "Override applied signal_id=%s new_label=%s by=%s",
            signal_id,
            request.new_label.upper(),
            request.override_by,
        )
