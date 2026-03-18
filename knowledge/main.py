"""
Knowledge Layer FastAPI Application — product-copilot-knowledge (port 8001).

Endpoints:
  POST /index/{source_name}    — trigger indexing for a source
  POST /search                 — hybrid semantic + keyword search
  POST /citations              — build citation bundle from search results
  GET  /freshness              — all source freshness statuses
  GET  /freshness/{source_name} — single source freshness status
  GET  /stats                  — Milvus collection row counts
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from db.base import get_engine
from ingestion.logging_config import get_logger
from knowledge.citation_engine import CitationEngine
from knowledge.freshness_tracker import FreshnessTracker
from knowledge.indexer import MilvusIndexer
from knowledge.indexing_service import KnowledgeIndexingService
from knowledge.schemas import (
    CitationRequest,
    CitationResponse,
    CitationSchema,
    FreshnessResponse,
    IndexingResponse,
    SearchRequest,
    SearchResultSchema,
)
from knowledge.search import HybridSearchEngine, SearchFilters
from knowledge.utils import CitationValidationError, NoResultsFoundError
from llm.llm_service import LLMService

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# App-level singletons — initialized in lifespan
# ---------------------------------------------------------------------------

_engine = None
_indexing_service: KnowledgeIndexingService | None = None
_search_engine: HybridSearchEngine | None = None
_citation_engine: CitationEngine | None = None
_freshness_tracker: FreshnessTracker | None = None
_milvus: MilvusIndexer | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _engine, _indexing_service, _search_engine, _citation_engine
    global _freshness_tracker, _milvus

    logger.info("Knowledge service starting — initializing components")
    _engine = get_engine()
    # KnowledgeIndexingService establishes Milvus connection (DP-KNW-01)
    _indexing_service = KnowledgeIndexingService(_engine)
    _milvus = _indexing_service._milvus
    _llm = _indexing_service._llm
    _search_engine = HybridSearchEngine(llm=_llm, milvus=_milvus, engine=_engine)
    _citation_engine = CitationEngine(_engine)
    _freshness_tracker = FreshnessTracker(_engine)
    logger.info("Knowledge service ready")
    yield
    logger.info("Knowledge service shutting down")


app = FastAPI(
    title="Product Copilot — Knowledge Service",
    version="0.1.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Global exception handler
# ---------------------------------------------------------------------------

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception on %s: %s: %s", request.url, type(exc).__name__, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.post("/index/{source_name}", response_model=IndexingResponse)
def index_source(source_name: str):
    """Trigger signal + document indexing for the given source."""
    sig_result = _indexing_service.index_for_source(source_name)
    doc_result = _indexing_service.index_documents_for_source(source_name)
    return IndexingResponse(
        attempted=sig_result.attempted + doc_result.attempted,
        indexed=sig_result.indexed + doc_result.indexed,
        skipped=sig_result.skipped + doc_result.skipped,
        failed=sig_result.failed + doc_result.failed,
    )


@app.post("/search", response_model=list[SearchResultSchema])
def search(request: SearchRequest):
    """Hybrid semantic + keyword search. Returns HTTP 404 if no results."""
    filters = SearchFilters(
        source_name=request.filters.source_name if request.filters else None,
        signal_type=request.filters.signal_type if request.filters else None,
        product_area=request.filters.product_area if request.filters else None,
        date_from=request.filters.date_from if request.filters else None,
        date_to=request.filters.date_to if request.filters else None,
    )
    try:
        results = _search_engine.search(request.query, filters, request.top_k)
    except NoResultsFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return [
        SearchResultSchema(
            record_id=r.record_id,
            record_type=r.record_type,
            source_name=r.source_name,
            raw_text=r.raw_text,
            rrf_score=r.rrf_score,
            metadata=r.metadata,
        )
        for r in results
    ]


@app.post("/citations", response_model=CitationResponse)
def build_citations(request: CitationRequest):
    """Build citation bundle from search results. Returns HTTP 422 on missing sources."""
    search_dicts = [
        {
            "record_id": str(r.record_id),
            "source_name": r.source_name,
        }
        for r in request.search_results
    ]
    try:
        bundle = _citation_engine.build_citations(search_dicts)
    except CitationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return CitationResponse(
        citations=[
            CitationSchema(
                marker=c.marker,
                source_name=c.source_name,
                record_id=c.record_id,
            )
            for c in bundle.citations
        ],
        sources_section=bundle.sources_section,
    )


@app.get("/freshness", response_model=list[FreshnessResponse])
def get_all_freshness():
    """Return freshness status for all tracked sources."""
    statuses = _freshness_tracker.get_all_freshness()
    return [
        FreshnessResponse(
            source_name=s.source_name,
            last_refreshed_at=s.last_refreshed_at,
            is_stale=s.is_stale,
            display_label=s.display_label,
        )
        for s in statuses
    ]


@app.get("/freshness/{source_name}", response_model=FreshnessResponse)
def get_freshness(source_name: str):
    """Return freshness status for a single source."""
    status = _freshness_tracker.get_freshness(source_name)
    return FreshnessResponse(
        source_name=status.source_name,
        last_refreshed_at=status.last_refreshed_at,
        is_stale=status.is_stale,
        display_label=status.display_label,
    )


@app.get("/stats")
def get_stats():
    """Return Milvus collection row counts."""
    return _milvus.get_collection_stats()
