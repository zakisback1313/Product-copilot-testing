"""
Pydantic request/response schemas for the Knowledge Layer HTTP API.
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Search schemas
# ---------------------------------------------------------------------------

class SearchFiltersSchema(BaseModel):
    source_name: str | None = None
    signal_type: str | None = None
    product_area: str | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None


class SearchRequest(BaseModel):
    query: str
    filters: SearchFiltersSchema | None = None
    top_k: int = 20


class SearchResultSchema(BaseModel):
    record_id: uuid.UUID
    record_type: str
    source_name: str
    raw_text: str
    rrf_score: float
    metadata: dict[str, Any] = {}


# ---------------------------------------------------------------------------
# Citation schemas
# ---------------------------------------------------------------------------

class CitationRequest(BaseModel):
    search_results: list[SearchResultSchema]


class CitationSchema(BaseModel):
    marker: str
    source_name: str
    record_id: uuid.UUID


class CitationResponse(BaseModel):
    citations: list[CitationSchema]
    sources_section: str


# ---------------------------------------------------------------------------
# Indexing schemas
# ---------------------------------------------------------------------------

class IndexingResponse(BaseModel):
    attempted: int
    indexed: int
    skipped: int
    failed: int


# ---------------------------------------------------------------------------
# Freshness schemas
# ---------------------------------------------------------------------------

class FreshnessResponse(BaseModel):
    source_name: str
    last_refreshed_at: datetime | None
    is_stale: bool
    display_label: str
