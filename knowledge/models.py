"""
SQLAlchemy ORM models for UNIT-03: Knowledge Layer.

Three PostgreSQL tables:
  - indexing_status   — per-record Milvus indexing state
  - source_freshness  — per-source last-refresh summary (upserted)
  - freshness_runs    — append-only refresh audit log
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class RecordType(str, enum.Enum):
    SIGNAL = "SIGNAL"
    DOCUMENT = "DOCUMENT"


class IndexingStatusEnum(str, enum.Enum):
    PENDING = "PENDING"
    INDEXED = "INDEXED"
    FAILED = "FAILED"


class FreshnessTrigger(str, enum.Enum):
    SCHEDULED = "SCHEDULED"
    MANUAL = "MANUAL"


# ---------------------------------------------------------------------------
# IndexingStatus
# ---------------------------------------------------------------------------


class IndexingStatus(Base):
    """
    Tracks whether a signal or document has been indexed into Milvus.

    Skip-if-INDEXED policy (BR-KNW-001): before indexing, check status == INDEXED.
    FAILED records are retried on the next indexing run.
    """

    __tablename__ = "indexing_status"
    __table_args__ = (
        UniqueConstraint("record_id", "record_type", name="uq_indexing_status_record"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    record_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    record_type: Mapped[RecordType] = mapped_column(
        Enum(RecordType, name="record_type_enum"), nullable=False
    )
    status: Mapped[IndexingStatusEnum] = mapped_column(
        Enum(IndexingStatusEnum, name="indexing_status_enum"),
        nullable=False,
        default=IndexingStatusEnum.PENDING,
    )
    milvus_pk: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(200), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


# ---------------------------------------------------------------------------
# SourceFreshness
# ---------------------------------------------------------------------------


class SourceFreshness(Base):
    """
    Per-source summary — one row per source, overwritten (upserted) on each refresh.

    Owned by UNIT-03 but written by UNIT-01's IngestionOrchestrationService
    via FreshnessTracker.record_refresh() (DP-KNW-05).
    """

    __tablename__ = "source_freshness"

    source_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_refreshed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


# ---------------------------------------------------------------------------
# FreshnessRun
# ---------------------------------------------------------------------------


class FreshnessRun(Base):
    """
    Append-only audit log — each successful refresh adds one row (BR-KNW-014).
    """

    __tablename__ = "freshness_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_name: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("source_freshness.source_name", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False)
    triggered_by: Mapped[FreshnessTrigger] = mapped_column(
        Enum(FreshnessTrigger, name="freshness_trigger_enum"), nullable=False
    )
