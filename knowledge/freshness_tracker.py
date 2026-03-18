"""
FreshnessTracker — LC-KNW-04 (STR-012).

Records data refresh events and provides read-only freshness status.

Write responsibility (DP-KNW-05):
  record_refresh() is called ONLY by IngestionOrchestrationService (UNIT-01)
  after each connector run. KnowledgeIndexingService never writes freshness.

Read consumers:
  UNIT-03 KnowledgeIndexingService (staleness checks)
  UNIT-04 query handlers and admin dashboard

Business rules enforced:
  BR-KNW-012: 24h staleness threshold
  BR-KNW-013: display_label format "Data as of YYYY-MM-DD HH:MM UTC"
  BR-KNW-014: dual-write — SourceFreshness upsert + FreshnessRun insert in one transaction
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ingestion.logging_config import get_logger
from knowledge.models import FreshnessRun, FreshnessTrigger, SourceFreshness

logger = get_logger(__name__)

_STALENESS_THRESHOLD_HOURS = 24


@dataclass
class FreshnessStatus:
    source_name: str
    last_refreshed_at: datetime | None
    is_stale: bool
    display_label: str


class FreshnessTracker:
    """
    Dual-write freshness tracking (BR-KNW-014):
      1. source_freshness — upserted per-source summary
      2. freshness_runs   — append-only audit log
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ------------------------------------------------------------------
    # Write (called by UNIT-01 only — DP-KNW-05)
    # ------------------------------------------------------------------

    def record_refresh(
        self,
        source_name: str,
        timestamp: datetime,
        record_count: int,
        triggered_by: FreshnessTrigger = FreshnessTrigger.SCHEDULED,
    ) -> None:
        """
        Dual-write in one transaction (BR-KNW-014):
          - UPSERT source_freshness row
          - INSERT freshness_runs row
        """
        with Session(self._engine) as session:
            # Upsert source_freshness
            existing = session.get(SourceFreshness, source_name)
            if existing:
                existing.last_refreshed_at = timestamp
                existing.record_count = record_count
                existing.is_stale = False
                session.merge(existing)
            else:
                session.add(SourceFreshness(
                    source_name=source_name,
                    last_refreshed_at=timestamp,
                    record_count=record_count,
                    is_stale=False,
                ))

            # Append freshness_runs row
            session.add(FreshnessRun(
                id=uuid.uuid4(),
                source_name=source_name,
                refreshed_at=timestamp,
                record_count=record_count,
                triggered_by=triggered_by,
            ))

            session.commit()
        logger.debug("Freshness recorded for source=%s at %s", source_name, timestamp)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_freshness(self, source_name: str) -> FreshnessStatus:
        """
        Return freshness status for one source.
        Unknown source → is_stale=True (BR-KNW-012).
        """
        with Session(self._engine) as session:
            row = session.get(SourceFreshness, source_name)

        if row is None:
            return FreshnessStatus(
                source_name=source_name,
                last_refreshed_at=None,
                is_stale=True,
                display_label="Data freshness unknown",
            )

        stale = self.is_stale(source_name)
        label = _format_label(row.last_refreshed_at)
        return FreshnessStatus(
            source_name=source_name,
            last_refreshed_at=row.last_refreshed_at,
            is_stale=stale,
            display_label=label,
        )

    def get_all_freshness(self) -> list[FreshnessStatus]:
        """Return freshness status for all tracked sources."""
        with Session(self._engine) as session:
            rows = session.query(SourceFreshness).all()

        return [
            FreshnessStatus(
                source_name=row.source_name,
                last_refreshed_at=row.last_refreshed_at,
                is_stale=_compute_stale(row.last_refreshed_at),
                display_label=_format_label(row.last_refreshed_at),
            )
            for row in rows
        ]

    def is_stale(
        self, source_name: str, threshold_hours: int = _STALENESS_THRESHOLD_HOURS
    ) -> bool:
        """
        True if source has not refreshed within threshold_hours (BR-KNW-012).
        Unknown source → True.
        """
        with Session(self._engine) as session:
            row = session.get(SourceFreshness, source_name)
        if row is None:
            return True
        return _compute_stale(row.last_refreshed_at, threshold_hours)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _compute_stale(
    last_refreshed_at: datetime | None,
    threshold_hours: int = _STALENESS_THRESHOLD_HOURS,
) -> bool:
    if last_refreshed_at is None:
        return True
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    delta_hours = (now - last_refreshed_at).total_seconds() / 3600
    return delta_hours > threshold_hours


def _format_label(last_refreshed_at: datetime | None) -> str:
    """Format: 'Data as of YYYY-MM-DD HH:MM UTC' (BR-KNW-013)."""
    if last_refreshed_at is None:
        return "Data freshness unknown"
    return f"Data as of {last_refreshed_at.strftime('%Y-%m-%d %H:%M')} UTC"
