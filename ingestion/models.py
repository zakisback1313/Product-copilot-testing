"""
UNIT-01 Domain Models.
SQLAlchemy ORM models for the ingestion layer.
Tables: ingested_signals, ingested_documents, ingestion_runs, source_freshness
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, DateTime, Enum, Float, Index, Integer,
    JSON, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from db.base import Base


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class SourceType(str, enum.Enum):
    JIRA_JSD = "JIRA_JSD"
    JIRA_IPD = "JIRA_IPD"
    KLAS = "KLAS"
    SALESFORCE = "SALESFORCE"
    CONFLUENCE = "CONFLUENCE"
    GOOGLE_DRIVE = "GOOGLE_DRIVE"


class IngestionStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    PARTIAL = "PARTIAL"


class RunType(str, enum.Enum):
    SCHEDULED = "SCHEDULED"
    MANUAL = "MANUAL"


class FreshnessStatus(str, enum.Enum):
    FRESH = "FRESH"
    STALE = "STALE"
    NEVER_RUN = "NEVER_RUN"


# ---------------------------------------------------------------------------
# RawSignal
# ---------------------------------------------------------------------------

class RawSignal(Base):
    """
    Normalized signal ingested from JIRA JSD, KLAS, or Salesforce.
    Schema: Minimal (Q1=A from functional design plan).
    """
    __tablename__ = "ingested_signals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type_enum"), nullable=False
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_enriched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint("source_id", "source_type", name="uq_signal_source"),
        Index("ix_signal_source_updated", "source_type", "updated_at"),
        Index("ix_signal_enriched", "is_enriched"),
    )

    def __repr__(self) -> str:
        return f"<RawSignal {self.source_type}:{self.source_id}>"


# ---------------------------------------------------------------------------
# RawDocument
# ---------------------------------------------------------------------------

class RawDocument(Base):
    """
    Normalized document ingested from Confluence, Google Drive, or JIRA IPD.
    Schema: Standard (Q2=B from functional design plan).
    """
    __tablename__ = "ingested_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    doc_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[SourceType] = mapped_column(
        Enum(SourceType, name="source_type_enum"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_modified: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    is_indexed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    __table_args__ = (
        UniqueConstraint("doc_id", "source_type", name="uq_document_source"),
        Index("ix_document_source_modified", "source_type", "last_modified"),
        Index("ix_document_indexed", "is_indexed"),
    )

    def __repr__(self) -> str:
        return f"<RawDocument {self.source_type}:{self.doc_id} '{self.title[:40]}'>"


# ---------------------------------------------------------------------------
# IngestionRun
# ---------------------------------------------------------------------------

class IngestionRun(Base):
    """Records the result of each connector execution (audit trail)."""
    __tablename__ = "ingestion_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    run_type: Mapped[RunType] = mapped_column(
        Enum(RunType, name="run_type_enum"), nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[IngestionStatus] = mapped_column(
        Enum(IngestionStatus, name="ingestion_status_enum"), nullable=False,
        default=IngestionStatus.RUNNING,
    )
    records_fetched: Mapped[int | None] = mapped_column(Integer, nullable=True)
    records_upserted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_run_source_started", "source_name", "started_at"),
        Index("ix_run_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<IngestionRun {self.source_name} {self.status} @ {self.started_at}>"


# ---------------------------------------------------------------------------
# SourceFreshness
# ---------------------------------------------------------------------------

class SourceFreshness(Base):
    """Tracks freshness state and last-run timestamps for each data source."""
    __tablename__ = "source_freshness"

    source_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_successful_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[FreshnessStatus] = mapped_column(
        Enum(FreshnessStatus, name="freshness_status_enum"),
        nullable=False,
        default=FreshnessStatus.NEVER_RUN,
    )
    is_stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    def __repr__(self) -> str:
        return f"<SourceFreshness {self.source_name} {self.status}>"
