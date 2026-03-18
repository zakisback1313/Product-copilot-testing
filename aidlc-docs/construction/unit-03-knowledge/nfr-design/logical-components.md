# Logical Components — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Overview

UNIT-03 introduces 5 logical components, all in `knowledge/`. `LLMService` (LC-ENC-01 from UNIT-02, `llm/llm_service.py`) is reused — no new LLM client. `FreshnessTracker` (LC-KNW-04) is instantiated here but called for writes by UNIT-01; UNIT-03 and UNIT-04 use it read-only.

---

## LC-KNW-01: MilvusIndexer (`knowledge/indexer.py`)

**Responsibility**: Manages all Milvus collection operations — schema creation, vector upsert, ANN search, collection stats. Uses the shared `"default"` connection alias established at `KnowledgeIndexingService` startup (DP-KNW-01).

**Interface**:
```python
class MilvusIndexer:
    def __init__(self): ...
        # Ensures signals_index and documents_index collections exist (create if not)

    def index_signal(self, record: dict) -> int:
        """Upsert one signal record. Returns Milvus pk. Retries 3x (DP-KNW-03)."""

    def index_document_chunk(self, record: dict) -> int:
        """Upsert one document chunk. Returns Milvus pk. Retries 3x (DP-KNW-03)."""

    def search(self, query_embedding: list[float], filters: dict, top_k: int) -> list[dict]:
        """ANN search on signals_index + documents_index. Returns top_k hits with metadata."""

    def get_collection_stats(self) -> dict:
        """Return row counts for signals_index and documents_index."""
```

**Key behaviors**:
- `__init__()` calls `utility.has_collection()` and creates schema + AUTOINDEX if missing (BR-KNW-004)
- All writes go through `_upsert_with_retry()` (DP-KNW-03)
- Search applies Milvus expr filters (BR-KNW-008)

**NFR patterns applied**: DP-KNW-01 (connection), DP-KNW-03 (Milvus retry), DP-KNW-07 (redacted logging)

---

## LC-KNW-02: HybridSearchEngine (`knowledge/search.py`)

**Responsibility**: Executes hybrid retrieval — Milvus ANN for semantic search and PostgreSQL ILIKE for keyword search — then fuses results with Reciprocal Rank Fusion (k=60).

**Interface**:
```python
class HybridSearchEngine:
    def __init__(self, llm: LLMService, milvus: MilvusIndexer, engine): ...

    def search(self, query: str, filters: SearchFilters, top_k: int = 20) -> list[SearchResult]:
        """Full hybrid search. Raises NoResultsFoundError if no results (BR-KNW-016)."""

    def semantic_search(self, query_embedding: list[float], filters: SearchFilters, top_k: int) -> list[SearchResult]:
        """ANN search via MilvusIndexer. Applies source/type/product/date filters (BR-KNW-008)."""

    def keyword_search(self, query: str, filters: SearchFilters, top_k: int) -> list[SearchResult]:
        """ILIKE search on RawSignal.raw_text and RawDocument.raw_text (BR-KNW-006)."""

    def fuse_results(self, semantic: list[SearchResult], keyword: list[SearchResult]) -> list[SearchResult]:
        """Reciprocal Rank Fusion k=60. Deduplicates and re-ranks (BR-KNW-007)."""
```

**Key behaviors**:
- Logs per-sub-step timing at DEBUG (DP-KNW-06)
- Raises `NoResultsFoundError` on empty fused result (BR-KNW-016)
- All 4 filter dimensions applied to both search arms (BR-KNW-008)

**NFR patterns applied**: DP-KNW-06 (timing), DP-KNW-07 (redacted logging)

---

## LC-KNW-03: CitationEngine (`knowledge/citation_engine.py`)

**Responsibility**: Converts a ranked list of search results into numbered inline citation markers and a formatted Sources section. Validates that cited sources still exist in the database.

**Interface**:
```python
class CitationEngine:
    def __init__(self, engine): ...

    def build_citations(self, search_results: list[SearchResult]) -> CitationBundle:
        """Assign [1][2][3] markers, validate existence, format sources (BR-KNW-009/010/011)."""

    def validate_citations(self, record_ids: list[UUID]) -> None:
        """Raises CitationValidationError if any record_id missing from DB (BR-KNW-011)."""

    def format_sources_section(self, citations: list[Citation]) -> str:
        """Returns markdown: '[1] JIRA | {record_id}\\n[2] Salesforce | {record_id}\\n...'"""
```

**Key behaviors**:
- Marker format: `[1]`, `[2]`, `[3]` (BR-KNW-009)
- Sources section: `source_name + record_id` only (BR-KNW-010)
- `validate_citations()` raises `CitationValidationError` on any missing source (BR-KNW-011)
- Caller (UNIT-04) handles `CitationValidationError`

**NFR patterns applied**: DP-KNW-07 (redacted logging)

---

## LC-KNW-04: FreshnessTracker (`knowledge/freshness_tracker.py`)

**Responsibility**: Records data refresh events (called by UNIT-01) and provides read-only freshness status for UNIT-04 query responses and the admin dashboard.

**Interface**:
```python
class FreshnessTracker:
    def __init__(self, engine): ...

    def record_refresh(self, source_name: str, timestamp: datetime, record_count: int, triggered_by: FreshnessTrigger) -> None:
        """Upsert source_freshness + append freshness_runs. Dual-write in one transaction (BR-KNW-014)."""

    def get_freshness(self, source_name: str) -> FreshnessStatus:
        """Returns FreshnessStatus with is_stale (24h threshold) and display_label (BR-KNW-012/013)."""

    def get_all_freshness(self) -> list[FreshnessStatus]:
        """Returns freshness for all sources — used by admin dashboard."""

    def is_stale(self, source_name: str, threshold_hours: int = 24) -> bool:
        """True if source not refreshed within threshold. Unknown source = stale (BR-KNW-012)."""
```

**Key behaviors**:
- `record_refresh()` called only by UNIT-01 (DP-KNW-05) — UNIT-03 never writes freshness
- Dual write: `source_freshness` upsert + `freshness_runs` insert in one transaction (BR-KNW-014)
- Display label: `"Data as of YYYY-MM-DD HH:MM UTC"` (BR-KNW-013)
- Unknown source → `is_stale=True` (BR-KNW-012)

**NFR patterns applied**: DP-KNW-07 (redacted logging)

---

## LC-KNW-05: KnowledgeIndexingService (`knowledge/indexing_service.py`)

**Responsibility**: Top-level orchestrator for the Knowledge Layer. Establishes Milvus connection at startup, instantiates all components, runs the per-source indexing loop for signals and documents, emits run-level logs, and fires failure alerts.

**Interface**:
```python
class KnowledgeIndexingService:
    def __init__(self, engine): ...
        # Calls connections.connect() — one-time Milvus connection (DP-KNW-01)
        # Instantiates: MilvusIndexer, LLMService, FreshnessTracker, AlertWebhookService

    def index_for_source(self, source_name: str) -> IndexingResult:
        """Index all unindexed signals for source. Per-record session (DP-KNW-02). Returns IndexingResult."""

    def index_documents_for_source(self, source_name: str) -> IndexingResult:
        """Index all unindexed document chunks for source. Per-chunk session. Returns IndexingResult."""
```

**Key behaviors**:
- Per-record exception isolation — one record failure does not stop the loop (DP-KNW-04)
- Fires `AlertWebhookService.notify_stale()` when `IndexingResult.failed > 0` (NFR-KNW-ALERT-01)
- Run-level INFO logs: started + completed with counts (NFR-KNW-OBS-01)
- Called by `EnrichmentService` (UNIT-02) after enrichment completion (BR-KNW-005) and by admin API (UNIT-04)

**NFR patterns applied**: DP-KNW-01 through DP-KNW-04, DP-KNW-07

---

## Component Integration Diagram

```
IngestionOrchestrationService (UNIT-01)
    |-- FreshnessTracker.record_refresh()   [write — DP-KNW-05]
    |-- EnrichmentService.enrich_signals()
            |
            v
    EnrichmentService (UNIT-02)
            |-- KnowledgeIndexingService.index_for_source()  [BR-KNW-005]
                    |
    KnowledgeIndexingService (LC-KNW-05)
            |-- connections.connect()  [once at startup, DP-KNW-01]
            |-- MilvusIndexer (LC-KNW-01)
            |       |-- _upsert_with_retry() [3x backoff, DP-KNW-03]
            |       |-- signals_index / documents_index [Milvus collections]
            |-- LLMService (LC-ENC-01, shared)
            |       |-- get_embedding() [15s timeout, 3-retry]
            |-- AlertWebhookService  [reused from ingestion.alert]
            |-- PostgreSQL  [IndexingStatus per record, DP-KNW-02]

    Admin API (UNIT-04) ──────────────────────────────────────────────────────┐
            |                                                                  │
            |-- KnowledgeIndexingService.index_for_source()  [manual trigger] │
            |-- HybridSearchEngine.search()  [query path]                     │
            |-- CitationEngine.build_citations()  [query path]                │
            |-- FreshnessTracker.get_all_freshness()  [admin dashboard, read] │
                                                                               │
    HybridSearchEngine (LC-KNW-02)  ◄─────────────────────────────────────────┘
            |-- LLMService.get_embedding()  [query embedding]
            |-- MilvusIndexer.search()  [ANN]
            |-- PostgreSQL ILIKE  [keyword]
            |-- fuse_results() RRF k=60  [BR-KNW-007]
            |-- raises NoResultsFoundError  [BR-KNW-016]

    CitationEngine (LC-KNW-03)
            |-- validate_citations()  [BR-KNW-011]
            |-- format_sources_section()  [BR-KNW-010]
            |-- raises CitationValidationError  [BR-KNW-011]

    FreshnessTracker (LC-KNW-04)  [read by UNIT-04, written by UNIT-01]
            |-- source_freshness  [PostgreSQL, upsert]
            |-- freshness_runs  [PostgreSQL, append-only]
```

---

## Security Compliance Summary

| Rule | Component | Implementation |
|---|---|---|
| SECURITY-12 | LC-KNW-05 | `MILVUS_HOST`, `MILVUS_PORT`, `DATABASE_URL` from env vars; never hardcoded |
| SECURITY-03 | All LC-KNW-* | `get_logger()` from `ingestion.logging_config` — `SensitiveDataFilter` applied |
| SECURITY-15 | LC-KNW-05, LC-KNW-02 | Per-record `try/except`; `sanitize_error()` used in all error logs |
