"""
Pydantic v2 schemas for the /query endpoint.
All public types are re-exported from api.query.schemas.
"""
from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class UseCaseLabel(str, Enum):
    ROADMAP_SYNTHESIS = "ROADMAP_SYNTHESIS"
    GAP_DETECTION = "GAP_DETECTION"
    LOST_DEAL_ANALYSIS = "LOST_DEAL_ANALYSIS"
    EXECUTIVE_INSIGHTS = "EXECUTIVE_INSIGHTS"
    UNKNOWN = "UNKNOWN"


# ---------------------------------------------------------------------------
# Nested value objects
# ---------------------------------------------------------------------------

class DateRange(BaseModel):
    """Optional date window applied to signal/document retrieval."""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def start_before_end(self) -> "DateRange":
        if self.start_date > self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class Citation(BaseModel):
    """A single inline citation reference included in a query response."""

    marker: str = Field(..., description="Inline citation marker, e.g. '[1]'")
    source_id: str
    source_type: str
    title: str
    excerpt: str = Field(default="", description="Short excerpt from source")
    url: Optional[str] = None
    available: bool = Field(
        default=True, description="False when source document is no longer accessible"
    )


class FreshnessWarning(BaseModel):
    """Warning emitted when a data source has not been refreshed recently."""

    source_name: str
    last_refreshed: Optional[str] = None  # ISO 8601 string
    staleness_hours: float
    warning_message: str


# ---------------------------------------------------------------------------
# Request
# ---------------------------------------------------------------------------

class QueryRequest(BaseModel):
    """
    Inbound query from the UI or API caller.
    BR-Q01: query must be non-empty, max 500 chars.
    """

    query: str = Field(
        ...,
        min_length=1,
        max_length=500,
        strip_whitespace=True,
        description="Natural-language question from the user",
    )
    product_area: Optional[str] = Field(
        default=None,
        description="Optional product area filter (e.g. 'Analytics')",
    )
    date_range: Optional[DateRange] = Field(
        default=None,
        description="Optional date window for signal/document retrieval",
    )


# ---------------------------------------------------------------------------
# Response
# ---------------------------------------------------------------------------

class QueryResponse(BaseModel):
    """Full response payload returned by POST /query."""

    response_text: str = Field(..., description="LLM-synthesised answer")
    citations: list[Citation] = Field(default_factory=list)
    sources_section: str = Field(
        default="", description="Formatted sources block appended to response"
    )
    freshness_label: str = Field(
        default="Up to date",
        description="High-level freshness indicator shown in UI",
    )
    freshness_warnings: list[FreshnessWarning] = Field(default_factory=list)
    use_case: UseCaseLabel = Field(default=UseCaseLabel.UNKNOWN)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

class IntentClassificationResult(BaseModel):
    """Result of LLM-based intent classification (QueryRouter)."""

    use_case: UseCaseLabel
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = ""


class SearchChunk(BaseModel):
    """A single retrieved chunk from the knowledge layer."""

    chunk_id: str
    source_id: str
    source_type: str
    content: str
    score: float
    metadata: dict = Field(default_factory=dict)
