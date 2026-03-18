"""
Pydantic v2 schemas for the /admin endpoints.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AdminSourceStatus(BaseModel):
    """Health summary for a single data source (GET /admin/sources)."""

    source_name: str
    display_name: str
    last_run_at: Optional[datetime] = None
    last_run_status: Optional[str] = None  # "SUCCESS" | "PARTIAL" | "FAILED"
    last_run_record_count: int = 0
    freshness_timestamp: Optional[datetime] = None
    is_stale: bool = False
    error_log_available: bool = False
    error_summary: Optional[str] = None


class PipelineMetrics(BaseModel):
    """
    Aggregated pipeline health metrics (GET /admin/metrics).
    alert_level: "ok" | "warning" | "critical"  (BR-A04)
    """

    total_signals_ingested: int = 0
    total_documents_ingested: int = 0
    enrichment_success_rate_pct: float = 0.0
    milvus_vector_count: int = 0
    avg_ingestion_run_duration_sec: float = 0.0
    last_ingestion_run_at: Optional[datetime] = None
    failed_sources_count: int = 0
    classification_override_count: int = 0
    per_source_record_counts: dict = Field(default_factory=dict)
    alert_level: str = "ok"


class RefreshResult(BaseModel):
    """
    Result of POST /admin/sources/{source_name}/refresh.
    status: "triggered" | "rate_limited" | "already_running" | "error"
    """

    source_name: str
    status: str
    triggered_at: Optional[datetime] = None
    next_eligible_at: Optional[datetime] = None
    message: str = ""


class ReviewQueueItem(BaseModel):
    """
    A signal awaiting human review of its auto-classification
    (GET /admin/review-queue).
    """

    signal_id: str
    source_id: str
    source_type: str
    raw_text: str
    current_label: str
    confidence_score: float
    flagged_at: Optional[datetime] = None
    has_human_override: bool = False


class ClassificationOverrideRequest(BaseModel):
    """
    Body for POST /admin/signals/{signal_id}/override.
    BR-A06: new_label must be one of the valid signal type values.
    """

    new_label: str = Field(
        ..., description="Valid values: BUG, ENHANCEMENT, SUPPORT, OTHER"
    )
    override_by: str = Field(..., description="Name or ID of the admin submitting")
    note: Optional[str] = Field(default=None, description="Optional justification")
