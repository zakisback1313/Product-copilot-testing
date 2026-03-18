# Code Summary — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — Code Generation
**Status**: Complete
**Stories**: STR-011, STR-012, STR-013

---

## File Inventory

### New files created

| File | Description |
|---|---|
| `knowledge/__init__.py` | Package init |
| `knowledge/models.py` | SQLAlchemy ORM: `IndexingStatus`, `SourceFreshness`, `FreshnessRun` |
| `knowledge/utils.py` | `sanitize_error()`, `NoResultsFoundError`, `CitationValidationError` |
| `knowledge/indexer.py` | `MilvusIndexer` — collection setup, upsert retry, ANN search |
| `knowledge/freshness_tracker.py` | `FreshnessTracker` — dual-write freshness tracking |
| `knowledge/citation_engine.py` | `CitationEngine` — citation markers, validation, formatting |
| `knowledge/search.py` | `HybridSearchEngine` — ILIKE + ANN + RRF k=60 |
| `knowledge/indexing_service.py` | `KnowledgeIndexingService` — top-level orchestrator |
| `knowledge/schemas.py` | Pydantic request/response schemas |
| `knowledge/main.py` | FastAPI app — 6 HTTP endpoints on port 8001 |
| `docker/Dockerfile.knowledge` | Container image for the knowledge service |
| `tests/unit/knowledge/__init__.py` | Test package init |
| `tests/unit/knowledge/conftest.py` | Shared fixtures (mock_milvus, mock_llm, sample_signal, sample_document) |
| `tests/unit/knowledge/test_models.py` | ORM model tests |
| `tests/unit/knowledge/test_indexer.py` | MilvusIndexer tests (insert, retry, search) |
| `tests/unit/knowledge/test_freshness_tracker.py` | FreshnessTracker tests (dual-write, staleness, label) |
| `tests/unit/knowledge/test_citation_engine.py` | CitationEngine tests (markers, format, validation) |
| `tests/unit/knowledge/test_search.py` | HybridSearchEngine tests (RRF, ILIKE, NoResultsFoundError) |
| `tests/unit/knowledge/test_indexing_service.py` | KnowledgeIndexingService tests (skip, index, alert, chunking) |
| `tests/unit/knowledge/test_main.py` | FastAPI endpoint tests |

### Modified files

| File | Change |
|---|---|
| `docker-compose.yml` | Added `knowledge` service; updated `ingestion` depends_on + env |
| `.env.example` | Added `KNOWLEDGE_SERVICE_URL` |
| `enrichment/enrichment_service.py` | Added `_trigger_indexing()` HTTP POST after enrichment run |

### No-change files (already correct)

| File | Reason |
|---|---|
| `requirements.txt` | `pymilvus>=2.4.0`, `fastapi`, `uvicorn` already present |

---

## Story Coverage

| Story | Title | Implemented By |
|---|---|---|
| STR-011 | Index enriched signals and documents into hybrid search store | `indexer.py`, `indexing_service.py`, `POST /index/{source_name}` |
| STR-012 | Display data freshness indicators on Copilot responses | `freshness_tracker.py`, `GET /freshness`, `GET /freshness/{source_name}` |
| STR-013 | Include source citations in every Copilot response | `citation_engine.py`, `POST /citations` |

---

## Key Design Decisions

| Decision | Detail |
|---|---|
| Standalone container | Knowledge service runs as `product-copilot-knowledge` on internal port 8001; not embedded in ingestion/API containers |
| Milvus connection once at startup | `connections.connect()` called once in `KnowledgeIndexingService.__init__()` (DP-KNW-01) |
| Per-record DB session | Each signal/document gets its own SQLAlchemy `Session` (DP-KNW-02) |
| Milvus AUTOINDEX | No explicit index type; Milvus selects optimal index automatically (BR-KNW-004) |
| Upsert retry | `tenacity @retry(stop=3, wait_exponential(2,2,8))` on Milvus insert+flush (DP-KNW-03, NFR-KNW-REL-01) |
| RRF k=60 | Industry-standard fusion constant; `1/(60+rank)` score per arm (BR-KNW-007) |
| Keyword search via ILIKE | No BM25/FTS; PostgreSQL ILIKE for PoC (BR-KNW-006) |
| Paragraph chunking | Documents split on `\n\n` before embedding (BR-KNW-002) |
| Freshness dual-write | `SourceFreshness` upsert + `FreshnessRun` append in one transaction (BR-KNW-014) |
| Indexing trigger via HTTP | `EnrichmentService._trigger_indexing()` fires HTTP POST to knowledge service; never raises (BR-ENC-003 pattern) |

---

## PoC Limitations

| Limitation | Note |
|---|---|
| No batch embedding | Each signal/chunk calls `LLMService.get_embedding()` individually — no batching (NFR-KNW-PERF-03 sequential) |
| ILIKE not true BM25 | PostgreSQL ILIKE is simple substring match; full BM25/FTS would improve keyword ranking |
| No Milvus authentication | gRPC connection uses no credentials — acceptable for local PoC only |
| No concurrent indexing | Sequential per-record loop; parallel processing deferred to post-PoC |
| Signal field mismatch | `RawSignal` and `RawDocument` models lack `source_name`/`raw_text` aliases; knowledge layer queries may need migration for those fields in production |
