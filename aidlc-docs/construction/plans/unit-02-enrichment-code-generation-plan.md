# Code Generation Plan — UNIT-02: Enrichment Pipeline

**Phase**: CONSTRUCTION — Code Generation
**Unit Directories**: `enrichment/`, `llm/`
**Stories**: STR-006, STR-007, STR-008, STR-009, STR-010, STR-015 (6 stories: 3 Must Have, 3 Should Have)
**Project Type**: Greenfield — Layered Monorepo

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-02: Enrichment Pipeline |
| Implementation Order | 2nd — depends on UNIT-01 (`ingested_signals`, `RawSignal` model, `ingestion.logging_config`, `ingestion.alert`) |
| Components | LC-ENC-01 (LLMService), LC-ENC-02 (SignalClassifier), LC-ENC-03 (ProductMapper), LC-ENC-04 (ThemeClusterer), LC-ENC-05 (PersonaExtractor), LC-ENC-06 (SentimentAnalyzer), LC-ENC-07 (EnrichmentService) |
| Database tables owned | `signal_classifications`, `signal_product_mappings`, `theme_clusters`, `signal_theme_assignments`, `signal_persona_extractions`, `signal_sentiment`, `enrichment_status`, `enrichment_runs` |
| External APIs | Truefoundry `/v1/chat/completions`, `/v1/embeddings` (OpenAI-compatible) |
| Integrates with | `IngestionOrchestrationService` (UNIT-01) — called after each successful connector run |
| Tech stack | `openai`, `tenacity`, `sqlalchemy`, `difflib` (stdlib), `pathlib` (stdlib) — no new packages |

---

## Story Traceability

| Story | Title | Priority | Implemented By |
|---|---|---|---|
| STR-006 | Automatically classify JSD tickets as Bug/Enhancement/Support | Must Have | Step 7 (SignalClassifier) |
| STR-007 | Map each signal to a product area | Must Have | Step 8 (ProductMapper) |
| STR-008 | Cluster semantically similar signals into themes | Must Have | Step 10 (ThemeClusterer) |
| STR-009 | Extract personas and topics referenced in signals | Should Have | Step 12 (PersonaExtractor) |
| STR-010 | Run sentiment analysis on customer feedback signals | Should Have | Step 14 (SentimentAnalyzer) |
| STR-015 | Review and override bug/enhancement classification | Should Have | Step 7 (SignalClassifier.override()) |

---

## Generation Steps

### Phase A: Shared LLM Module (`llm/`)

- [x] **Step 1** — Create `llm/__init__.py`
  - Empty init to make `llm` a Python package

- [x] **Step 2** — Create `llm/llm_service.py` (LC-ENC-01, COMP-13)
  - `LLMService` class with `complete()` and `get_embedding()` methods
  - `openai.OpenAI` client with `base_url`, `api_key`, `timeout=15.0` (NFR-ENC-PERF-01)
  - `@retry` via tenacity on both methods: `stop_after_attempt(3)`, `wait_exponential(multiplier=2, min=2, max=4)`, retry on `APIStatusError`, `APITimeoutError`, `APIConnectionError`, `reraise=True` (DP-ENC-01)
  - Reads `TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY`, `TRUEFOUNDRY_MODEL` (default `claude-sonnet-4-6`), `TRUEFOUNDRY_EMBEDDING_MODEL` from env (SECURITY-12)

---

### Phase B: Enrichment DB Models

- [x] **Step 3** — Create `enrichment/__init__.py`
  - Empty init

- [x] **Step 4** — Create `enrichment/models.py`
  - SQLAlchemy ORM models for all 8 UNIT-02 tables
  - `SignalClassification` — `signal_id` (PK/FK), `signal_type` (Enum), `confidence_score`, `raw_llm_response`, `classified_at`, `is_human_override` (Bool, default False)
  - `SignalProductMapping` — `signal_id` (PK/FK), `product_area` (String), `confidence_score`, `classified_at`
  - `ThemeCluster` — `id` (UUID PK), `label` (String), `centroid_embedding` (JSON), `signal_count` (Integer), `created_at`, `updated_at`
  - `SignalThemeAssignment` — `signal_id` (PK/FK), `cluster_id` (FK → `theme_clusters.id`), `distance_score`, `assigned_at`
  - `SignalPersonaExtraction` — `signal_id` (PK/FK), `personas` (JSON), `topics` (JSON), `extracted_at`
  - `SignalSentiment` — `signal_id` (PK/FK), `sentiment_label` (Enum), `sentiment_score` (Float), `analyzed_at`
  - `EnrichmentStatus` — `signal_id` (PK/FK), `overall_status` (Enum), `completed_steps` (JSON), `failed_steps` (JSON), `enriched_at`, `attempt_count` (Integer, default 1)
  - `EnrichmentRun` — `id` (UUID PK), `triggered_by` (Enum), `source_name`, `started_at`, `completed_at`, `status` (Enum), `signals_attempted`, `signals_complete`, `signals_partial`, `signals_failed`
  - All Enums: `SignalType`, `SentimentLabel`, `EnrichmentOverallStatus`, `EnrichmentRunStatus`, `EnrichmentTrigger`

---

### Phase C: Enrichment Utilities

- [x] **Step 5** — Create `enrichment/db_utils.py`
  - `write_with_retry(session, record)` — tenacity `@retry`, `stop_after_attempt(3)`, `wait_fixed(1)`, retry on `OperationalError`/`DisconnectionError`, `reraise=True`; calls `session.merge(record)` then `session.flush()` (DP-ENC-02)
  - `sanitize_error(exc: Exception) -> str` — returns `f"{type(exc).__name__}: {str(exc)[:200]}"` — strips stack traces; never includes `raw_text` (BR-ENC-010)

---

### Phase D: Enrichment Components

- [x] **Step 6** — Create `enrichment/classifiers/__init__.py`, `enrichment/clustering/__init__.py`, `enrichment/extractors/__init__.py`, `enrichment/analyzers/__init__.py`
  - Empty inits for sub-packages

- [x] **Step 7** — Create `enrichment/classifiers/signal_classifier.py` (LC-ENC-02, STR-006, STR-015)
  - `ClassificationResult` dataclass: `signal_type: str`, `confidence_score: float`, `raw_llm_response: str`
  - `SignalClassifier.__init__(llm: LLMService)` — loads `classify.txt` prompt (BR-ENC-011/TSD-ENC-04); raises `ConfigurationError` if file missing
  - `classify(raw_text: str) -> ClassificationResult` — builds prompt, calls `llm.complete()`, parses label from response; invalid label → `OTHER`, `confidence_score=0.0` (BR-ENC-011)
  - `override(signal_id: UUID, new_label: str, session: Session) -> None` — writes `SignalClassification` with `confidence_score=1.0`, `is_human_override=True`; blocks LLM re-classification (BR-ENC-012)

- [x] **Step 8** — Create `enrichment/classifiers/product_mapper.py` (LC-ENC-03, STR-007)
  - `ProductMappingResult` dataclass: `product_area: str`
  - `ProductMapper.__init__(llm: LLMService)` — calls `_load_product_areas()` (raises `ConfigurationError` if `PRODUCT_AREAS` empty, BR-ENC-013); loads `map_product.txt` prompt
  - `map(raw_text: str) -> ProductMappingResult` — calls `llm.complete()`, fuzzy-matches response via `difflib.get_close_matches(cutoff=0.8)` (BR-ENC-014); no match → `"OTHER"`

- [x] **Step 9** — Create `enrichment/clustering/cosine.py`
  - `cosine_distance(a: list[float], b: list[float]) -> float` — `1 - dot(a,b)/(norm(a)*norm(b))`; pure Python (no numpy for PoC)
  - `running_mean_centroid(old: list[float], n: int, new: list[float]) -> list[float]` — `(old * n + new) / (n + 1)` (BR-ENC-016)

- [x] **Step 10** — Create `enrichment/clustering/theme_clusterer.py` (LC-ENC-04, STR-008)
  - `ThemeClusterer.__init__(llm: LLMService, engine)` — reads `THEME_CLUSTER_DISTANCE_THRESHOLD` (default `0.3`); loads `label_cluster.txt` prompt
  - `assign_or_create(signal_id: UUID, embedding: list[float], session: Session) -> UUID` — loads all clusters, finds nearest by cosine distance; assigns if ≤ threshold (updates centroid via running mean BR-ENC-016), else creates new cluster with `"Theme-{6-char-hex}"` label (BR-ENC-015/017)
  - `label_unlabeled_clusters(session: Session) -> None` — finds clusters with default label pattern, calls `llm.complete()` with up to 5 sample signal texts, updates label (BR-ENC-017)

- [x] **Step 11** — Create `enrichment/extractors/persona_extractor.py` (LC-ENC-05, STR-009)
  - `PersonaExtractionResult` dataclass: `personas: list[str]`, `topics: list[str]`
  - `PersonaExtractor.__init__(llm: LLMService)` — loads `extract_personas.txt` prompt
  - `extract(raw_text: str) -> PersonaExtractionResult` — calls `llm.complete()`, parses JSON from response; empty list if none found (BR-ENC-019); no normalization (BR-ENC-020)

- [x] **Step 12** — Create `enrichment/analyzers/sentiment_analyzer.py` (LC-ENC-06, STR-010)
  - `SentimentResult` dataclass: `sentiment_label: str`, `sentiment_score: float`
  - `SentimentAnalyzer.__init__(llm: LLMService)` — loads `sentiment.txt` prompt
  - `analyze(raw_text: str) -> SentimentResult` — calls `llm.complete()`, parses label and score; score clamped to `[-1.0, 1.0]`; parse failure → `score=0.0`, `label=NEUTRAL` (BR-ENC-021)

---

### Phase E: EnrichmentService Orchestrator

- [x] **Step 13** — Create `enrichment/enrichment_service.py` (LC-ENC-07)
  - `EnrichmentService.__init__(engine)` — instantiates all components (DP-ENC-04); `AlertWebhookService` imported from `ingestion.alert`
  - `enrich_signals(signal_ids: list[UUID]) -> None` — creates `EnrichmentRun`, fetches signals, iterates calling `_enrich_single_signal()`, calls `label_unlabeled_clusters()`, calls `_finalize_run()`
  - `_enrich_single_signal(signal: RawSignal, run_id: UUID) -> None` — skips if `is_enriched=True` (BR-ENC-006); opens single session (DP-ENC-03); runs 5 steps with per-step `try/except` (DP-ENC-05); writes `EnrichmentStatus` and sets `signal.is_enriched=True` (BR-ENC-005); commits session
  - `_finalize_run(run_id: UUID, session: Session) -> None` — counts statuses, sets `EnrichmentRun.status` (`SUCCESS`/`PARTIAL`/`FAILED`), calls `alert.notify_stale()` on `FAILED` (DP-ENC-07)
  - `get_logger()` from `ingestion.logging_config`; `SensitiveDataFilter` applied (BR-ENC-025)

---

### Phase F: Prompt Files

- [x] **Step 14** — Create `enrichment/prompts/classify.txt`
  - System prompt for signal classification: instructs LLM to return one of `BUG`, `ENHANCEMENT`, `SUPPORT`, `OTHER` with confidence score
  - Format: `{text}` placeholder for signal content

- [x] **Step 15** — Create `enrichment/prompts/map_product.txt`
  - System prompt for product area mapping: instructs LLM to return one product area from the provided list `{areas}`
  - Format: `{text}` and `{areas}` placeholders

- [x] **Step 16** — Create `enrichment/prompts/label_cluster.txt`
  - System prompt for cluster label generation: instructs LLM to return a short (2–4 word) meaningful theme label based on sample signal texts
  - Format: `{signals}` placeholder

- [x] **Step 17** — Create `enrichment/prompts/extract_personas.txt`
  - System prompt for persona and topic extraction: instructs LLM to return JSON with `"personas"` and `"topics"` arrays
  - Format: `{text}` placeholder

- [x] **Step 18** — Create `enrichment/prompts/sentiment.txt`
  - System prompt for sentiment analysis: instructs LLM to return JSON with `"label"` (`POSITIVE`/`NEGATIVE`/`NEUTRAL`/`MIXED`) and `"score"` (float `-1.0` to `1.0`)
  - Format: `{text}` placeholder

---

### Phase G: Integration with Ingestion (UNIT-01 Updates)

- [x] **Step 19** — Update `ingestion/orchestration_service.py`
  - Accept `enrichment_service: Optional[EnrichmentService]` in `__init__()` (default `None` for backward compat)
  - After each successful/partial connector run with `new_record_ids`, call `enrichment_service.enrich_signals(new_record_ids)` wrapped in `try/except` (BR-ENC-003: if `EnrichmentService` unavailable, log WARNING and continue)

- [x] **Step 20** — Update `ingestion/main.py`
  - Import `EnrichmentService` from `enrichment.enrichment_service`
  - Instantiate `EnrichmentService(engine=engine)` before `IngestionOrchestrationService`
  - Pass `enrichment_service=enrichment_service` to `IngestionOrchestrationService`

- [x] **Step 21** — Update `ingestion/Dockerfile`
  - Add `COPY enrichment/ ./enrichment/` and `COPY llm/ ./llm/` after existing `COPY ingestion/` line

---

### Phase H: Unit Tests

- [x] **Step 22** — Create `tests/unit/enrichment/__init__.py`
  - Empty init

- [x] **Step 23** — Create `tests/unit/enrichment/conftest.py`
  - `mock_llm` fixture — `MagicMock(spec=LLMService)` with configurable `complete.return_value` and `get_embedding.return_value`
  - `db_session` fixture — reuse in-memory SQLite engine from UNIT-01 conftest pattern; create all UNIT-02 tables
  - `sample_signal` factory — `RawSignal` with `id=uuid4()`, `raw_text="test signal text"`, `is_enriched=False`
  - `sample_cluster` factory — `ThemeCluster` with known centroid

- [x] **Step 24** — Create `tests/unit/enrichment/test_llm_service.py`
  - `complete()` returns string on success
  - `complete()` retries on `APIStatusError` (5xx), succeeds on second attempt
  - `complete()` raises after 3 failed attempts
  - `get_embedding()` returns float list on success
  - Timeout set to 15.0 on client

- [x] **Step 25** — Create `tests/unit/enrichment/test_signal_classifier.py`
  - `classify()` returns `BUG` when LLM returns "BUG"
  - `classify()` returns `OTHER` with `confidence=0.0` for invalid LLM label (BR-ENC-011)
  - `classify()` parses confidence from LLM response
  - `override()` writes `SignalClassification` with `is_human_override=True`, `confidence_score=1.0` (BR-ENC-012)
  - `classify()` returns raw_llm_response truncated to 500 chars

- [x] **Step 26** — Create `tests/unit/enrichment/test_product_mapper.py`
  - `map()` returns matching product area (exact)
  - `map()` returns closest product area above 80% similarity (BR-ENC-014)
  - `map()` returns `"OTHER"` when no match above 80%
  - `ProductMapper.__init__()` raises `ConfigurationError` when `PRODUCT_AREAS` env var missing (BR-ENC-013)

- [x] **Step 27** — Create `tests/unit/enrichment/test_theme_clusterer.py`
  - `assign_or_create()` creates new cluster when no clusters exist
  - `assign_or_create()` assigns to existing cluster when distance ≤ threshold
  - `assign_or_create()` creates new cluster when distance > threshold (BR-ENC-015)
  - `assign_or_create()` updates centroid via running mean (BR-ENC-016)
  - New cluster gets `"Theme-{6-char-hex}"` placeholder label (BR-ENC-017)
  - `cosine_distance()` returns 0.0 for identical vectors

- [x] **Step 28** — Create `tests/unit/enrichment/test_persona_extractor.py`
  - `extract()` returns personas and topics from LLM JSON response
  - `extract()` returns empty lists when LLM returns no personas (BR-ENC-019)
  - `extract()` stores personas as-is without normalization (BR-ENC-020)
  - `extract()` handles malformed LLM JSON response gracefully

- [x] **Step 29** — Create `tests/unit/enrichment/test_sentiment_analyzer.py`
  - `analyze()` returns `POSITIVE` label with positive score
  - `analyze()` clamps score > 1.0 to 1.0 (BR-ENC-021)
  - `analyze()` clamps score < -1.0 to -1.0 (BR-ENC-021)
  - `analyze()` returns `NEUTRAL` / `score=0.0` on parse failure (BR-ENC-021)

- [x] **Step 30** — Create `tests/unit/enrichment/test_enrichment_service.py`
  - `enrich_signals()` skips signal with `is_enriched=True` (BR-ENC-006)
  - All 5 steps called for a new signal
  - `EnrichmentStatus.overall_status=COMPLETE` when all steps succeed
  - `EnrichmentStatus.overall_status=PARTIAL` when some steps fail
  - `EnrichmentStatus.overall_status=FAILED` when all steps fail
  - `is_enriched=True` set regardless of step outcomes (BR-ENC-005)
  - LLM exception caught per-step; pipeline continues to next step (BR-ENC-008)
  - `AlertWebhookService.notify_stale()` called on `FAILED` run (NFR-ENC-ALERT-01)
  - `enrich_signals()` handles missing `EnrichmentService` gracefully in orchestrator (BR-ENC-003)

---

### Phase I: Documentation

- [x] **Step 31** — Create `aidlc-docs/construction/unit-02-enrichment/code/code-summary.md`
  - File inventory (all created/modified files with paths)
  - Story coverage table (STR-006 through STR-010, STR-015)
  - Key design decisions (session per signal, retry in LLMService, component singletons)
  - PoC limitations (cosine distance in pure Python, no Milvus in UNIT-02, prompt files are stubs)

---

## Step Summary

| Phase | Steps | Scope |
|---|---|---|
| A: LLM Module | 1–2 | `llm/` shared module with retry + timeout |
| B: DB Models | 3–4 | 8 SQLAlchemy models for enrichment tables |
| C: Utilities | 5 | DB write retry helper, error sanitizer |
| D: Components | 6–12 | 5 enrichment components + cosine utils |
| E: Orchestrator | 13 | `EnrichmentService` — full pipeline orchestrator |
| F: Prompts | 14–18 | 5 LLM prompt template files |
| G: Integration | 19–21 | Updates to orchestration_service.py, main.py, Dockerfile |
| H: Tests | 22–30 | Unit tests for all 7 components + service |
| I: Docs | 31 | Code summary markdown |
| **Total** | **31 steps** | **6 stories covered** |
