# Code Summary — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Code Generation

---

## File Inventory

### New Files Created

| File | Component | Description |
|---|---|---|
| `llm/__init__.py` | — | LLM package init |
| `llm/llm_service.py` | LC-ENC-01 | Shared LLM client — completions + embeddings, tenacity retry, 15s timeout |
| `enrichment/__init__.py` | — | Enrichment package init |
| `enrichment/models.py` | — | 8 SQLAlchemy ORM models, 5 enums |
| `enrichment/db_utils.py` | — | `write_with_retry()`, `sanitize_error()` |
| `enrichment/classifiers/__init__.py` | — | Sub-package init |
| `enrichment/classifiers/signal_classifier.py` | LC-ENC-02 | BUG/ENHANCEMENT/SUPPORT/OTHER + admin override |
| `enrichment/classifiers/product_mapper.py` | LC-ENC-03 | Product area mapping with difflib fuzzy match |
| `enrichment/clustering/__init__.py` | — | Sub-package init |
| `enrichment/clustering/cosine.py` | — | Pure-Python cosine distance + running mean centroid |
| `enrichment/clustering/theme_clusterer.py` | LC-ENC-04 | Nearest-centroid clustering + deferred label job |
| `enrichment/extractors/__init__.py` | — | Sub-package init |
| `enrichment/extractors/persona_extractor.py` | LC-ENC-05 | Persona and topic extraction |
| `enrichment/analyzers/__init__.py` | — | Sub-package init |
| `enrichment/analyzers/sentiment_analyzer.py` | LC-ENC-06 | Sentiment label + score with clamping |
| `enrichment/enrichment_service.py` | LC-ENC-07 | Top-level orchestrator — 5-step pipeline, session mgmt, alerting |
| `enrichment/prompts/classify.txt` | — | Classification prompt template |
| `enrichment/prompts/map_product.txt` | — | Product area mapping prompt template |
| `enrichment/prompts/label_cluster.txt` | — | Cluster label generation prompt template |
| `enrichment/prompts/extract_personas.txt` | — | Persona extraction prompt template |
| `enrichment/prompts/sentiment.txt` | — | Sentiment analysis prompt template |
| `tests/unit/enrichment/__init__.py` | — | Test package init |
| `tests/unit/enrichment/conftest.py` | — | Shared fixtures (mock_llm, db_session, sample_signal, sample_cluster) |
| `tests/unit/enrichment/test_llm_service.py` | — | LLMService tests — retry, timeout, embeddings |
| `tests/unit/enrichment/test_signal_classifier.py` | — | Classifier tests — label parsing, override, edge cases |
| `tests/unit/enrichment/test_product_mapper.py` | — | Product mapper tests — exact/fuzzy/OTHER |
| `tests/unit/enrichment/test_theme_clusterer.py` | — | Clusterer tests — create/assign/centroid/cosine |
| `tests/unit/enrichment/test_persona_extractor.py` | — | Persona extractor tests — parse/empty/malformed |
| `tests/unit/enrichment/test_sentiment_analyzer.py` | — | Sentiment tests — labels/clamping/parse failure |
| `tests/unit/enrichment/test_enrichment_service.py` | — | Service tests — skip/partial/failed/alert/orchestrator guard |

### Modified Files

| File | Change |
|---|---|
| `ingestion/orchestration_service.py` | Added `enrichment_service` param to `__init__`; calls `enrich_signals()` after each successful connector run with try/except guard (BR-ENC-003) |
| `ingestion/main.py` | Instantiates `EnrichmentService` and passes to `IngestionOrchestrationService` |
| `ingestion/Dockerfile` | Added `COPY enrichment/ ./enrichment/` and `COPY llm/ ./llm/` |

---

## Story Coverage

| Story | Title | Status | Implemented By |
|---|---|---|---|
| STR-006 | Automatically classify JSD tickets as Bug/Enhancement/Support | Done | `SignalClassifier.classify()` |
| STR-007 | Map each signal to a product area | Done | `ProductMapper.map()` |
| STR-008 | Cluster semantically similar signals into themes | Done | `ThemeClusterer.assign_or_create()` |
| STR-009 | Extract personas and topics referenced in signals | Done | `PersonaExtractor.extract()` |
| STR-010 | Run sentiment analysis on customer feedback signals | Done | `SentimentAnalyzer.analyze()` |
| STR-015 | Review and override bug/enhancement classification | Done | `SignalClassifier.override()` |

---

## Key Design Decisions

1. **Single session per signal** (DP-ENC-03) — `get_session()` context manager opened once in `_enrich_single_signal()`; all 5 step writes use `flush()`; single `commit()` at end
2. **LLM retry in LLMService** (DP-ENC-01) — tenacity `@retry` on `complete()` and `get_embedding()`; 2 retries with 2s/4s exponential backoff; all enrichment components get retry transparently
3. **Component singletons** (DP-ENC-04) — all 6 components instantiated once at `EnrichmentService.__init__()`; prompts loaded at startup via `pathlib`
4. **No new Python packages** — all NFR patterns satisfied by existing dependencies (`openai`, `tenacity`, `sqlalchemy`) + stdlib (`difflib`, `pathlib`, `math`)

---

## PoC Limitations

| Limitation | Impact | Future Fix |
|---|---|---|
| Cosine distance in pure Python (`math` only) | Slow for large embedding vectors (>1000 dims) | Replace with `numpy.dot` / `scipy.spatial.distance` |
| Centroid stored as PostgreSQL JSON | No vector indexing — cluster lookup is O(n) full scan | Migrate to Milvus or pgvector when signal volume grows |
| Prompt files are stubs | Classification/sentiment quality depends on real prompt engineering | Iterate prompt content in production without code changes (restart container) |
| `label_unlabeled_clusters()` counts all EnrichmentStatuses, not just the current run | Run-level statistics (complete/partial/failed) slightly inaccurate for multi-run scenarios | Add run_id FK to EnrichmentStatus and filter by run_id |
| No re-enrichment mechanism beyond admin override (STR-015) | Signals with stale enrichment data cannot be bulk-re-enriched | Implement admin bulk re-queue endpoint in UNIT-04 |
