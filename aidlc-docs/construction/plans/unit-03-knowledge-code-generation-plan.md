# Code Generation Plan — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — Code Generation
**Unit Directories**: `knowledge/`
**Stories**: STR-011, STR-012, STR-013 (3 Must Have)
**Project Type**: Greenfield — Layered Monorepo

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-03: Knowledge Layer |
| Implementation Order | 3rd — depends on UNIT-01 (`ingested_signals`, `ingested_documents`, `ingestion.logging_config`, `ingestion.alert`) and UNIT-02 (enrichment metadata tables) |
| New Container | `product-copilot-knowledge` — standalone FastAPI service on internal port 8001 |
| Components | LC-KNW-01 (MilvusIndexer), LC-KNW-02 (HybridSearchEngine), LC-KNW-03 (CitationEngine), LC-KNW-04 (FreshnessTracker), LC-KNW-05 (KnowledgeIndexingService) |
| Database tables owned | `indexing_status`, `source_freshness`, `freshness_runs` (PostgreSQL); `signals_index`, `documents_index` (Milvus) |
| External APIs | Milvus gRPC :19530 (pymilvus), Truefoundry embeddings (via shared LLMService) |
| Integrates with | `EnrichmentService` (UNIT-02) — called after enrichment via HTTP POST; `product-copilot-api` (UNIT-04) — consumes search/citation/freshness HTTP endpoints |
| Tech stack additions | `pymilvus>=2.3.0` (new), `fastapi`, `uvicorn` (already in requirements.txt from prior units or to be added) |

---

## Story Traceability

| Story | Title | Priority | Implemented By |
|---|---|---|---|
| STR-011 | Index enriched signals and documents into hybrid search store | Must Have | Steps 4, 7, 8 (MilvusIndexer, KnowledgeIndexingService) |
| STR-012 | Display data freshness indicators on Copilot responses | Must Have | Step 5 (FreshnessTracker), Step 10 (GET /freshness endpoint) |
| STR-013 | Include source citations in every Copilot response | Must Have | Step 6 (CitationEngine), Step 10 (POST /citations endpoint) |

---

## Generation Steps

### Phase A: Package Setup & DB Models

- [x] **Step 1** — Create `knowledge/__init__.py`
  - Empty init to make `knowledge` a Python package

- [x] **Step 2** — Create `knowledge/models.py`
  - SQLAlchemy ORM models for all 3 PostgreSQL tables
  - `IndexingStatus` — `id` (UUID PK), `record_id` (UUID), `record_type` (Enum: SIGNAL/DOCUMENT), `status` (Enum: PENDING/INDEXED/FAILED), `milvus_pk` (BigInt, nullable), `indexed_at` (DateTime, nullable), `error_message` (String 200, nullable), `attempt_count` (Integer, default 1)
  - `SourceFreshness` — `source_name` (String PK), `last_refreshed_at` (DateTime), `record_count` (Integer), `is_stale` (Boolean)
  - `FreshnessRun` — `id` (UUID PK), `source_name` (String FK), `refreshed_at` (DateTime), `record_count` (Integer), `triggered_by` (Enum: SCHEDULED/MANUAL)
  - Enums: `RecordType`, `IndexingStatusEnum`, `FreshnessTrigger`
  - UniqueConstraint on (`record_id`, `record_type`) in `IndexingStatus`

---

### Phase B: Utilities & Custom Exceptions

- [x] **Step 3** — Create `knowledge/utils.py`
  - `sanitize_error(exc: Exception) -> str` — `f"{type(exc).__name__}: {str(exc)[:200]}"`
  - `class NoResultsFoundError(Exception)` — raised by `HybridSearchEngine.search()` on empty results (BR-KNW-016)
  - `class CitationValidationError(Exception)` — raised by `CitationEngine.validate_citations()` on missing source (BR-KNW-011)

---

### Phase C: MilvusIndexer

- [x] **Step 4** — Create `knowledge/indexer.py` (LC-KNW-01)
  - `MilvusIndexer.__init__()` — ensures `signals_index` and `documents_index` collections exist; creates schema + AUTOINDEX if not (BR-KNW-004)
  - `signals_index` schema: pk (Int64 auto), signal_id (VarChar 36), embedding (FloatVector 1536), source_name, signal_type, product_area, theme_cluster_id, sentiment_label, sentiment_score (Float), personas (VarChar 512), topics (VarChar 512), indexed_at (Int64)
  - `documents_index` schema: pk (Int64 auto), document_id (VarChar 36), chunk_index (Int32), embedding (FloatVector 1536), source_name, chunk_text (VarChar 2048), indexed_at (Int64)
  - `_upsert_with_retry(collection_name, record)` — `@retry(stop=3, wait_exponential(2,2,8), MilvusException|ConnectionRefusedError|OSError, reraise=True)` (DP-KNW-03, NFR-KNW-REL-01)
  - `index_signal(record: dict) -> int` — calls `_upsert_with_retry("signals_index", record)`; returns Milvus pk
  - `index_document_chunk(record: dict) -> int` — calls `_upsert_with_retry("documents_index", record)`
  - `search(query_embedding, filters: dict, top_k: int) -> list[dict]` — ANN search on `signals_index` + `documents_index`; applies Milvus expr from filters; returns list of hit dicts with metadata
  - `get_collection_stats() -> dict` — returns `{"signals_index": row_count, "documents_index": row_count}`

---

### Phase D: FreshnessTracker

- [x] **Step 5** — Create `knowledge/freshness_tracker.py` (LC-KNW-04, STR-012)
  - `FreshnessTracker.__init__(engine)`
  - `record_refresh(source_name, timestamp, record_count, triggered_by)` — dual-write in one transaction: UPSERT `SourceFreshness` + INSERT `FreshnessRun`; sets `is_stale=False` (BR-KNW-014)
  - `get_freshness(source_name) -> FreshnessStatus` — SELECT from `source_freshness`; compute `is_stale` (24h, BR-KNW-012); format `display_label` as `"Data as of YYYY-MM-DD HH:MM UTC"` (BR-KNW-013); unknown source → `is_stale=True`
  - `get_all_freshness() -> list[FreshnessStatus]` — returns all rows
  - `is_stale(source_name, threshold_hours=24) -> bool`
  - `FreshnessStatus` dataclass: `source_name`, `last_refreshed_at`, `is_stale`, `display_label`

---

### Phase E: CitationEngine

- [x] **Step 6** — Create `knowledge/citation_engine.py` (LC-KNW-03, STR-013)
  - `Citation` dataclass: `marker` (str), `source_name` (str), `record_id` (UUID), `is_valid` (bool, default True)
  - `CitationBundle` dataclass: `citations` (list[Citation]), `sources_section` (str)
  - `CitationEngine.__init__(engine)`
  - `build_citations(search_results: list[dict]) -> CitationBundle` — assign `[1]`, `[2]`, `[3]` markers (BR-KNW-009); call `validate_citations()`; call `format_sources_section()`
  - `validate_citations(record_ids: list[UUID]) -> None` — check existence in `ingested_signals` OR `ingested_documents`; raise `CitationValidationError` if any missing (BR-KNW-011)
  - `format_sources_section(citations) -> str` — `"[{i}] {source_name} | {record_id}"` per line (BR-KNW-010)

---

### Phase F: HybridSearchEngine

- [x] **Step 7** — Create `knowledge/search.py` (LC-KNW-02, STR-011)
  - `SearchFilters` dataclass: `source_name`, `signal_type`, `product_area`, `date_range` (all Optional)
  - `SearchResult` dataclass: `record_id` (UUID), `record_type` (str), `source_name` (str), `raw_text` (str), `semantic_score` (float), `keyword_rank` (Optional[int]), `rrf_score` (float), `metadata` (dict)
  - `HybridSearchEngine.__init__(llm: LLMService, milvus: MilvusIndexer, engine)`
  - `search(query, filters, top_k=20) -> list[SearchResult]` — embed query → parallel semantic + keyword → fuse → raise `NoResultsFoundError` if empty → return top_k; DEBUG timing (DP-KNW-06, BR-KNW-016)
  - `semantic_search(query_embedding, filters, top_k) -> list[SearchResult]` — calls `MilvusIndexer.search()` with filter expr; returns SearchResult list with `semantic_score`
  - `keyword_search(query, filters, top_k) -> list[SearchResult]` — SQLAlchemy ILIKE on `RawSignal.raw_text` + `RawDocument.raw_text`; applies `source_name`, `signal_type`, `product_area`, `date_range` filters; returns ranked SearchResult list (BR-KNW-006, BR-KNW-008)
  - `fuse_results(semantic, keyword) -> list[SearchResult]` — RRF k=60; deduplicates on `record_id`; sorts descending by `rrf_score` (BR-KNW-007)

---

### Phase G: KnowledgeIndexingService

- [x] **Step 8** — Create `knowledge/indexing_service.py` (LC-KNW-05, STR-011)
  - `KnowledgeIndexingService.__init__(engine)` — calls `connections.connect(host=MILVUS_HOST, port=MILVUS_PORT)` (DP-KNW-01); instantiates `MilvusIndexer`, `LLMService`, `AlertWebhookService`
  - `index_for_source(source_name: str) -> IndexingResult` — fetch unindexed signals (BR-KNW-001); sequential loop (NFR-KNW-PERF-03); per-record `_index_single_signal()`; log run-level INFO; alert if `failed > 0` (NFR-KNW-ALERT-01); return `IndexingResult`
  - `index_documents_for_source(source_name: str) -> IndexingResult` — fetch unindexed documents; chunk on `"\n\n"` (BR-KNW-002); embed each chunk; `_index_single_chunk()`; per-record session (DP-KNW-02)
  - `_index_single_signal(signal) -> str` — per-record session; skip if INDEXED (BR-KNW-001); embed; call `MilvusIndexer.index_signal()` with full enrichment metadata (BR-KNW-003); write `IndexingStatus`; return `"indexed"`, `"skipped"`, or `"failed"` (DP-KNW-02, DP-KNW-04)
  - `_index_single_chunk(document_id, chunk_index, chunk_text, source_name) -> str` — same pattern as `_index_single_signal`
  - `IndexingResult` dataclass: `attempted`, `indexed`, `skipped`, `failed`

---

### Phase H: FastAPI HTTP Layer

- [x] **Step 9** — Create `knowledge/schemas.py`
  - `SearchRequest` — `query: str`, `filters: SearchFiltersSchema (optional)`, `top_k: int = 20`
  - `SearchFiltersSchema` — `source_name`, `signal_type`, `product_area`, `date_from`, `date_to` (all Optional)
  - `SearchResultSchema` — `record_id`, `record_type`, `source_name`, `raw_text`, `rrf_score`, `metadata`
  - `CitationRequest` — `search_results: list[SearchResultSchema]`
  - `CitationResponse` — `citations: list[CitationSchema]`, `sources_section: str`
  - `CitationSchema` — `marker`, `source_name`, `record_id`
  - `IndexingResponse` — `attempted`, `indexed`, `skipped`, `failed`
  - `FreshnessResponse` — `source_name`, `last_refreshed_at`, `is_stale`, `display_label`

- [x] **Step 10** — Create `knowledge/main.py`
  - FastAPI app with 6 routes using `KnowledgeIndexingService`, `HybridSearchEngine`, `CitationEngine`, `FreshnessTracker` as app-level singletons (initialized in `lifespan` event)
  - `POST /index/{source_name}` → `KnowledgeIndexingService.index_for_source()` + `index_documents_for_source()` → `IndexingResponse`
  - `POST /search` → `HybridSearchEngine.search()` → `list[SearchResultSchema]`; catches `NoResultsFoundError` → HTTP 404
  - `POST /citations` → `CitationEngine.build_citations()` → `CitationResponse`; catches `CitationValidationError` → HTTP 422
  - `GET /freshness` → `FreshnessTracker.get_all_freshness()` → `list[FreshnessResponse]`
  - `GET /freshness/{source_name}` → `FreshnessTracker.get_freshness()` → `FreshnessResponse`
  - `GET /stats` → `MilvusIndexer.get_collection_stats()` → `dict`
  - Global exception handler logs ERROR + returns HTTP 500

---

### Phase I: Infrastructure Files

- [x] **Step 11** — Create `docker/Dockerfile.knowledge`
  - `FROM python:3.11-slim`, `WORKDIR /app`
  - Install system deps: `libpq-dev gcc`
  - `COPY requirements.txt .` + `RUN pip install --no-cache-dir -r requirements.txt`
  - `COPY db/ ./db/`, `COPY ingestion/ ./ingestion/`, `COPY llm/ ./llm/`, `COPY knowledge/ ./knowledge/`
  - `CMD ["uvicorn", "knowledge.main:app", "--host", "0.0.0.0", "--port", "8001"]`

- [x] **Step 12** — Update `docker-compose.yml` — add `knowledge` service
  - `build.context: .`, `dockerfile: docker/Dockerfile.knowledge`
  - `container_name: product-copilot-knowledge`
  - `env_file: .env`, `environment: MILVUS_HOST: milvus, MILVUS_PORT: 19530`
  - `depends_on: postgres (service_healthy), milvus (service_started)`
  - No host port mapping (internal only)
  - Update `ingestion` service: add `depends_on: knowledge: service_started`, add `KNOWLEDGE_SERVICE_URL: http://knowledge:8001`

- [x] **Step 13** — Update `requirements.txt` — add `pymilvus>=2.3.0`, `fastapi>=0.110.0`, `uvicorn>=0.29.0` (if not already present)

- [x] **Step 14** — Update `.env.example` — add `MILVUS_HOST`, `MILVUS_PORT`, `KNOWLEDGE_SERVICE_URL`

---

### Phase J: Ingestion/Enrichment Update

- [x] **Step 15** — Update `enrichment/enrichment_service.py`
  - Add `_trigger_indexing(source_name: str) -> None` method — HTTP POST to `{KNOWLEDGE_SERVICE_URL}/index/{source_name}` with 5s timeout; `try/except` logs WARNING on failure, never raises (BR-ENC-003 pattern)
  - Call `self._trigger_indexing(source_name)` in `enrich_signals()` after enrichment run completes (after `_finalize_run()`)
  - Read `KNOWLEDGE_SERVICE_URL` from env (default `http://knowledge:8001`) in `__init__()`
  - Remove any previously added direct `KnowledgeIndexingService` import (if any)

---

### Phase K: Unit Tests

- [x] **Step 16** — Create `tests/unit/knowledge/__init__.py` — empty init

- [x] **Step 17** — Create `tests/unit/knowledge/conftest.py`
  - `mock_milvus` fixture — `MagicMock(spec=MilvusIndexer)` with configurable `search.return_value`, `index_signal.return_value=1`
  - `mock_llm` fixture — `MagicMock(spec=LLMService)` with `get_embedding.return_value=[0.1]*1536`
  - `db_session` + `engine` fixtures — in-memory SQLite; create all UNIT-03 tables
  - `sample_signal` factory — `RawSignal` with `id=uuid4()`, `raw_text="test signal"`, `is_enriched=True`, `source_name="JIRA"`
  - `sample_document` factory — `RawDocument` with `id=uuid4()`, `raw_text="para one\n\npara two"`, `source_name="Confluence"`

- [x] **Step 18** — Create `tests/unit/knowledge/test_models.py`
  - `IndexingStatus` created with `status=PENDING` and retrieved
  - `SourceFreshness` upsert (merge) overwrites previous row
  - `FreshnessRun` append-only — two inserts produce two rows
  - UniqueConstraint on (`record_id`, `record_type`) raises `IntegrityError` on duplicate

- [x] **Step 19** — Create `tests/unit/knowledge/test_indexer.py`
  - `index_signal()` calls `collection.insert()` with correct schema fields
  - `index_signal()` retries on `MilvusException`, succeeds on second attempt
  - `index_signal()` raises after 3 failed attempts (`reraise=True`)
  - `search()` passes filter expr to `collection.search()`
  - `get_collection_stats()` returns counts for both collections

- [x] **Step 20** — Create `tests/unit/knowledge/test_freshness_tracker.py`
  - `record_refresh()` upserts `SourceFreshness` and appends `FreshnessRun`
  - `record_refresh()` called twice → one `SourceFreshness` row, two `FreshnessRun` rows (BR-KNW-014)
  - `get_freshness()` returns `is_stale=True` for source last refreshed 25h ago (BR-KNW-012)
  - `get_freshness()` returns `is_stale=False` for source refreshed 1h ago
  - `get_freshness()` returns `is_stale=True` for unknown source (BR-KNW-012)
  - `display_label` format matches `"Data as of YYYY-MM-DD HH:MM UTC"` (BR-KNW-013)

- [x] **Step 21** — Create `tests/unit/knowledge/test_citation_engine.py`
  - `build_citations()` returns `[1]`, `[2]`, `[3]` markers for 3 results (BR-KNW-009)
  - `format_sources_section()` returns `"[1] JIRA | {uuid}"` format (BR-KNW-010)
  - `validate_citations()` raises `CitationValidationError` when `record_id` not in DB (BR-KNW-011)
  - `validate_citations()` passes silently when all record IDs exist

- [x] **Step 22** — Create `tests/unit/knowledge/test_search.py`
  - `fuse_results()` RRF k=60 — item in both lists scores higher than item in one list
  - `fuse_results()` deduplicates on `record_id`
  - `keyword_search()` returns results matching ILIKE pattern
  - `keyword_search()` applies `source_name` filter correctly (BR-KNW-008)
  - `search()` raises `NoResultsFoundError` when both semantic and keyword return empty (BR-KNW-016)
  - `search()` logs DEBUG timing (DP-KNW-06)

- [x] **Step 23** — Create `tests/unit/knowledge/test_indexing_service.py`
  - `_index_single_signal()` returns `"skipped"` for already-INDEXED signal (BR-KNW-001)
  - `_index_single_signal()` writes `IndexingStatus(status=INDEXED)` on success
  - `_index_single_signal()` writes `IndexingStatus(status=FAILED)` on Milvus error
  - `index_for_source()` skips signals, increments skipped counter
  - `index_for_source()` calls `AlertWebhookService.notify_stale()` when `failed > 0` (NFR-KNW-ALERT-01)
  - Document chunking splits `"para one\n\npara two"` into 2 chunks (BR-KNW-002)
  - Empty chunks from `"\n\n\n"` are discarded (BR-KNW-002)

- [x] **Step 24** — Create `tests/unit/knowledge/test_main.py`
  - `POST /index/{source_name}` returns `IndexingResponse` with counts
  - `POST /search` returns list of search result schemas
  - `POST /search` returns HTTP 404 when `NoResultsFoundError` raised
  - `POST /citations` returns `CitationResponse` with markers and sources section
  - `POST /citations` returns HTTP 422 when `CitationValidationError` raised
  - `GET /freshness` returns list of all freshness statuses
  - `GET /freshness/{source_name}` returns single freshness status

---

### Phase L: Documentation

- [x] **Step 25** — Create `aidlc-docs/construction/unit-03-knowledge/code/code-summary.md`
  - File inventory (all created/modified files with paths)
  - Story coverage table (STR-011, STR-012, STR-013)
  - Key design decisions (standalone container, per-record session, Milvus AUTOINDEX, RRF k=60)
  - PoC limitations (no batch embedding, ILIKE not true BM25, no Milvus authentication)

---

## Step Summary

| Phase | Steps | Scope |
|---|---|---|
| A: Package + Models | 1–2 | `knowledge/__init__.py`, `knowledge/models.py` (3 tables, enums) |
| B: Utilities | 3 | `knowledge/utils.py` — sanitize_error + custom exceptions |
| C: MilvusIndexer | 4 | `knowledge/indexer.py` — collection setup, upsert retry, ANN search |
| D: FreshnessTracker | 5 | `knowledge/freshness_tracker.py` — dual-write, staleness, display label |
| E: CitationEngine | 6 | `knowledge/citation_engine.py` — markers, validation, format |
| F: HybridSearchEngine | 7 | `knowledge/search.py` — ILIKE + ANN + RRF k=60 |
| G: IndexingService | 8 | `knowledge/indexing_service.py` — Milvus connect, indexing loop, alerts |
| H: FastAPI Layer | 9–10 | `knowledge/schemas.py`, `knowledge/main.py` — 6 HTTP endpoints |
| I: Infrastructure | 11–14 | Dockerfile.knowledge, docker-compose.yml update, requirements.txt, .env.example |
| J: Enrichment Update | 15 | `enrichment/enrichment_service.py` — HTTP POST trigger |
| K: Unit Tests | 16–24 | 9 test files covering all components and endpoints |
| L: Documentation | 25 | code-summary.md |
| **Total** | **25 steps** | **3 stories covered** |
