"""
SQLAlchemy ORM models for UNIT-02: Enrichment Pipeline.

All 8 enrichment tables use separate-table-per-enrichment-type design (Q3=B).
Primary key for per-signal tables is signal_id (FK to ingested_signals.id).
"""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class SignalType(str, enum.Enum):
    BUG = "BUG"
    ENHANCEMENT = "ENHANCEMENT"
    SUPPORT = "SUPPORT"
    OTHER = "OTHER"


class SentimentLabel(str, enum.Enum):
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"
    NEUTRAL = "NEUTRAL"
    MIXED = "MIXED"


class EnrichmentOverallStatus(str, enum.Enum):
    PENDING = "PENDING"
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class EnrichmentRunStatus(str, enum.Enum):
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class EnrichmentTrigger(str, enum.Enum):
    INGESTION_PUSH = "INGESTION_PUSH"
    SCHEDULED = "SCHEDULED"


# ---------------------------------------------------------------------------
# Per-signal enrichment tables
# ---------------------------------------------------------------------------


class SignalClassification(Base):
    """
    Bug/Enhancement/Support/Other classification for each signal (COMP-07, STR-006).
    Primary key is signal_id — one classification per signal.
    Admin override: is_human_override=True, confidence_score=1.0 (BR-ENC-012).
    """

    __tablename__ = "signal_classifications"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    signal_type: Mapped[SignalType] = mapped_column(
        Enum(SignalType, name="signal_type_enum"), nullable=False
    )
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_llm_response: Mapped[str | None] = mapped_column(
        String(500), nullable=True  # truncated to 500 chars per domain spec
    )
    classified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )
    is_human_override: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )


class SignalProductMapping(Base):
    """
    Product area assignment for each signal (COMP-08, STR-007).
    Primary key is signal_id — one mapping per signal.
    """

    __tablename__ = "signal_product_mappings"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    product_area: Mapped[str] = mapped_column(String(255), nullable=False)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    classified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )


class ThemeCluster(Base):
    """
    Discovered theme cluster with centroid stored as JSON float array (COMP-09, STR-008).
    No Milvus in UNIT-02 — centroids stored in PostgreSQL for PoC.
    """

    __tablename__ = "theme_clusters"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    centroid_embedding: Mapped[list] = mapped_column(JSON, nullable=False)
    signal_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )


class SignalThemeAssignment(Base):
    """
    Maps each signal to its assigned ThemeCluster (COMP-09, STR-008).
    Primary key is signal_id — one cluster assignment per signal.
    """

    __tablename__ = "signal_theme_assignments"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    cluster_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("theme_clusters.id", ondelete="SET NULL"),
        nullable=False,
    )
    distance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )


class SignalPersonaExtraction(Base):
    """
    Persona and topic extractions for each signal (COMP-10, STR-009).
    personas stored as JSON list — no normalization to fixed taxonomy (BR-ENC-020).
    Empty list [] is a valid successful result (BR-ENC-019).
    """

    __tablename__ = "signal_persona_extractions"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    personas: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    topics: Mapped[list | None] = mapped_column(JSON, nullable=True)
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )


class SignalSentiment(Base):
    """
    Sentiment analysis results for each signal (COMP-11, STR-010).
    sentiment_score range: [-1.0, 1.0] — clamped if LLM returns out-of-range (BR-ENC-021).
    """

    __tablename__ = "signal_sentiment"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    sentiment_label: Mapped[SentimentLabel] = mapped_column(
        Enum(SentimentLabel, name="sentiment_label_enum"), nullable=False
    )
    sentiment_score: Mapped[float] = mapped_column(Float, nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )


class EnrichmentStatus(Base):
    """
    Overall enrichment status and per-step outcomes for each signal (Q5=B partial enrichment).
    is_enriched=True on RawSignal is set after all steps are attempted (BR-ENC-005).
    failed_steps contains sanitized error descriptions only — no stack traces (BR-ENC-010).
    """

    __tablename__ = "enrichment_status"

    signal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ingested_signals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    overall_status: Mapped[EnrichmentOverallStatus] = mapped_column(
        Enum(EnrichmentOverallStatus, name="enrichment_overall_status_enum"),
        nullable=False,
    )
    completed_steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    failed_steps: Mapped[list | None] = mapped_column(JSON, nullable=True)
    enriched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


# ---------------------------------------------------------------------------
# Run audit table
# ---------------------------------------------------------------------------


class EnrichmentRun(Base):
    """
    Audit trail for each enrichment pipeline execution.
    Multiple runs may exist for the same signals — each is an independent record (BR-ENC-023).
    A stuck RUNNING run (process crash) is recovered by the next triggered run (BR-ENC-022).
    """

    __tablename__ = "enrichment_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    triggered_by: Mapped[EnrichmentTrigger] = mapped_column(
        Enum(EnrichmentTrigger, name="enrichment_trigger_enum"), nullable=False
    )
    source_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False, default=datetime.utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )
    status: Mapped[EnrichmentRunStatus] = mapped_column(
        Enum(EnrichmentRunStatus, name="enrichment_run_status_enum"),
        nullable=False,
        default=EnrichmentRunStatus.RUNNING,
    )
    signals_attempted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signals_complete: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signals_partial: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signals_failed: Mapped[int | None] = mapped_column(Integer, nullable=True)
