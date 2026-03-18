# Code Generation Plan — UNIT-04: Query API + LLM Integration

**Phase**: CONSTRUCTION — Code Generation
**Unit Directories**: `api/`, `llm/prompts/` (new templates), modifications to `enrichment/`, `docker-compose.yml`, `.env.example`, `requirements.txt`
**Stories**: STR-014, STR-016, STR-017, STR-018, STR-019, STR-020, STR-021 (7 stories)
**Project Type**: Greenfield — Layered Monorepo

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-04: Query API + LLM Integration |
| Implementation Order | 4th — depends on UNIT-01 (ingested data), UNIT-02 (enrichment), UNIT-03 (knowledge layer code) |
| Container | `product-copilot-api` — combined API + knowledge, port 8000 (replaces `product-copilot-knowledge`) |
| Components | COMP-17 (FastAPI App), COMP-18 (Query Handlers + QueryRouter), COMP-19 (AdminService), SVC-04 (QueryOrchestrationService) |
| Knowledge layer | Direct Python imports from `knowledge/` (no HTTP — combined container per Q15=B) |
| LLM calls | `httpx.AsyncClient` → Truefoundary API |
| DB tables read | All UNIT-01/02/03 tables; no new tables owned by UNIT-04 |
| Files modified | `enrichment/enrichment_service.py`, `docker-compose.yml`, `.env.example`, `requirements.txt`, `llm/llm_service.py` |

---

## Story Traceability

| Story | Title | Priority | Implemented By |
|---|---|---|---|
| STR-014 | Roadmap Signal Synthesis (UC-01) | Must Have | Steps 7, 8, 9 (RoadmapSynthesisHandler, QueryOrchestrationService, /query route) |
| STR-016 | Gap Detection — specific demand (UC-02) | Must Have | Steps 7, 8, 9 (RoadmapGapDetectionHandler) |
| STR-017 | Gap Detection — all gaps summary (UC-02) | Must Have | Steps 7, 8, 9 (RoadmapGapDetectionHandler — show-all-gaps logic) |
| STR-018 | Lost Deal Analysis (UC-03) | Must Have | Steps 7, 8, 9 (LostDealAnalysisHandler) |
| STR-019 | Lost deal trends over time (UC-03) | Should Have | Steps 7, 8, 9 (LostDealAnalysisHandler — trend sub-type) |
| STR-020 | Executive Insight Brief (UC-04) | Must Have | Steps 7, 8, 9 (ExecutiveInsightHandler) |
| STR-021 | QoQ complaint theme trends (UC-04) | Must Have | Steps 7, 8, 9 (ExecutiveInsightHandler — QoQ sub-type) |

Admin stories implemented by this unit:
| STR-026 | Manual refresh trigger | Must Have | Steps 10, 11 (AdminService, /admin/sources/{source}/refresh) |

---

## Generation Steps

### Phase A: Package Setup + Utilities

- [x] **Step 1** — Create `api/__init__.py` and `api/utils.py`
  - `api/__init__.py` — empty package init
  - `api/utils.py`:
    - `sanitize_error(exc: Exception) -> str` — `f"{type(exc).__name__}: {str(exc)[:200]}"`
    - Custom exceptions: `KnowledgeUnavailableError`, `LLMUnavailableError`, `QueryValidationError`
    - `get_logger(name: str)` — import from `ingestion.logging_config` (reuse UNIT-01 logger)

---

### Phase B: Middleware

- [x] **Step 2** — Create middleware package: `api/middleware/__init__.py`, `api/middleware/security_headers.py`, `api/middleware/logging_middleware.py`, `api/middleware/request_size.py`
  - `SecurityHeadersMiddleware` — X-Frame-Options, X-Content-Type-Options, HSTS, CSP (DP-API-05, SECURITY-04)
  - `StructuredLoggingMiddleware` — logs method, path (no body/params), status, duration_ms at INFO (DP-API-06, SECURITY-03)
  - `RequestSizeLimitMiddleware` — rejects body > 1 MB with HTTP 413 (DP-API-07, SECURITY-05)

---

### Phase C: Pydantic Schemas

- [x] **Step 3** — Create `api/query/__init__.py` and `api/query/schemas.py`
  - `DateRange` — `start_date: date`, `end_date: date`; validator: start ≤ end
  - `QueryRequest` — `query: str` (min=1, max=500, strip_whitespace), `product_area: str | None`, `date_range: DateRange | None`
  - `UseCaseLabel` — Enum: ROADMAP_SYNTHESIS, GAP_DETECTION, LOST_DEAL_ANALYSIS, EXECUTIVE_INSIGHTS, UNKNOWN
  - `Citation` — marker, source_id, source_type, title, excerpt, url, available (bool)
  - `FreshnessWarning` — source_name, last_refreshed, staleness_hours, warning_message
  - `QueryResponse` — response_text, citations, sources_section, freshness_label, freshness_warnings, use_case
  - `IntentClassificationResult` — use_case (UseCaseLabel), confidence (float), reasoning (str)
  - `SearchChunk` — chunk_id, source_id, source_type, content, score, metadata (dict)

- [x] **Step 4** — Create `api/admin/__init__.py` and `api/admin/schemas.py`
  - `AdminSourceStatus` — source_name, display_name, last_run_at, last_run_status, last_run_record_count, freshness_timestamp, is_stale, error_log_available, error_summary
  - `PipelineMetrics` — total_signals_ingested, total_documents_ingested, enrichment_success_rate_pct, milvus_vector_count, avg_ingestion_run_duration_sec, last_ingestion_run_at, failed_sources_count, classification_override_count, per_source_record_counts, alert_level (str: "ok"|"warning"|"critical")
  - `RefreshResult` — source_name, status, triggered_at, next_eligible_at, message
  - `ReviewQueueItem` — signal_id, source_id, source_type, raw_text, current_label, confidence_score, flagged_at, has_human_override
  - `ClassificationOverrideRequest` — new_label, override_by, note (optional)

---

### Phase D: LLM Prompt Templates (Jinja2)

- [x] **Step 5** — Create all 5 Jinja2 prompt templates in `llm/prompts/`:
  - `intent_classification.j2` — classifies query into one of 4 use cases; returns JSON `{use_case, confidence, reasoning}`
  - `roadmap_synthesis.j2` — UC-01: synthesize JSD + KLAS signals into themes; include inline [n] citation markers; append unclassified footnote if needed
  - `gap_detection.j2` — UC-02: assess COVERED/PARTIAL GAP/FULL GAP per demand; Jira Ideas (IPD) as authoritative source; clarification prompt for ambiguous queries
  - `lost_deal_analysis.j2` — UC-03: analyze Salesforce + KLAS data for loss drivers; disclaimer for < 3 deals; trend instructions for QoQ sub-type
  - `executive_insights.j2` — UC-04: structured brief with 3 required sections (Risk Areas, Competitive Pressures, Investment Signals); "Insufficient data" for empty sections

---

### Phase E: LLMService — New `classify_intent()` Method

- [x] **Step 6** — MODIFY `llm/llm_service.py` — add `classify_intent()` method
  - Signature: `async def classify_intent(self, query: str) -> dict`
  - Renders `intent_classification.j2` with query text
  - Single-turn LLM call (not chat format)
  - Returns parsed JSON dict `{use_case, confidence, reasoning}`
  - On parse failure or confidence < 0.5: returns `{use_case: "unknown", confidence: 0.0, reasoning: "parse_failed"}`
  - Uses same `_call_with_retry()` + `LLM_TIMEOUT_SEC` timeout

---

### Phase F: Query Handlers (COMP-18)

- [x] **Step 7** — Create `api/query/handlers.py`
  - `QueryRouter` — `async def route(query, llm_service) -> IntentClassificationResult` (calls classify_intent with tenacity retry DP-API-02)
  - `RoadmapSynthesisHandler`:
    - `build_filters()` — source_types: [JIRA_JSD, KLAS], exclude_status: [unclassified]
    - `get_prompt_name()` → "roadmap_synthesis"
    - `post_process()` — count unclassified signals; append footnote if > 0
  - `RoadmapGapDetectionHandler`:
    - `build_filters()` — source_types: [JIRA_JSD, KLAS, CONFLUENCE, GOOGLE_DRIVE, JIRA_IPD]
    - `get_prompt_name()` → "gap_detection"
    - `post_process()` — gap count pagination (> 10 gaps: note "Showing 10 of N")
  - `LostDealAnalysisHandler`:
    - `build_filters()` — source_types: [SALESFORCE, KLAS]
    - `get_prompt_name()` → "lost_deal_analysis"
    - `pre_check()` — count Salesforce deals; return early response if count == 0; inject disclaimer if < 3
  - `ExecutiveInsightHandler`:
    - `build_filters()` — source_types: all 5 source types
    - `get_prompt_name()` → "executive_insights"
  - `HANDLER_MAP: dict[UseCaseLabel, BaseHandler]` — maps use case to handler

---

### Phase G: QueryOrchestrationService (SVC-04)

- [x] **Step 8** — Create `api/query/query_service.py`
  - `QueryOrchestrationService.__init__()` — receives: llm_service, search_engine, citation_engine, freshness_tracker, prompt_templates dict
  - `_failure_timestamps: deque[datetime]` — rolling error rate counter
  - `_record_failure_and_check_alert()` — evict old timestamps, append new, fire webhook if ≥ threshold (DP-API-03)
  - `_search_with_retry()` — tenacity 3-attempt/1s-delay wrapping `search_engine.search()` (DP-API-01)
  - `_synthesize_with_retry()` — tenacity 2-attempt/no-delay wrapping `llm_service.synthesize()` (DP-API-02)
  - `_get_freshness_with_retry()` — tenacity 3-attempt/1s-delay wrapping `freshness_tracker.get_all_freshness()` (DP-API-01)
  - `_build_freshness_label()` — "Up to date" or "Some sources may be stale" (BR-F02)
  - `handle(request: QueryRequest) -> QueryResponse` — full 9-step query lifecycle with stage timing (DP-API-04); catches KnowledgeUnavailableError + LLMUnavailableError → graceful responses; calls `_record_failure_and_check_alert()` on any failure
  - All business rules: no-results handling (BR-LLM05), LLM unavailable (BR-LLM04), knowledge unavailable (NFR-R01)

---

### Phase H: Query Router (HTTP)

- [x] **Step 9** — Create `api/query/router.py`
  - `query_router = APIRouter()`
  - `POST /` → `submit_query(body: QueryRequest, request: Request) -> QueryResponse`
    - Retrieves `query_service` from `request.app.state`
    - Returns `await query_service.handle(body)`
    - FastAPI auto-validates QueryRequest (422 on validation failure)

---

### Phase I: AdminService (COMP-19)

- [x] **Step 10** — Create `api/admin/admin_service.py`
  - `CONFIGURED_SOURCES` — static list of 6 source names: JIRA_JSD, JIRA_IPD, SALESFORCE, KLAS, CONFLUENCE, GOOGLE_DRIVE
  - `_manual_trigger_times: dict[str, datetime]` — in-memory rate limit store (NFR-A01)
  - `_is_rate_limited(source_name) -> tuple[bool, int]` — returns (is_limited, seconds_remaining)
  - `get_sources_status() -> list[AdminSourceStatus]` — queries ingestion_runs + source_freshness; sorts FAILED first (BR-A02)
  - `trigger_refresh(source_name: str) -> RefreshResult` — rate limit check → already-running check → POST to `http://ingestion:8002/trigger/{source_name}` (BR-A01)
  - `get_pipeline_metrics() -> PipelineMetrics` — PostgreSQL aggregation queries + Milvus stats; computes alert_level (BR-A04: < 80% → warning, < 60% → critical)
  - `get_review_queue() -> list[ReviewQueueItem]` — signal_classifications WHERE confidence < 0.7 AND no override, LIMIT 50
  - `submit_override(signal_id, request: ClassificationOverrideRequest)` — validates label (BR-A06), updates signal_classifications (BR-A05)

---

### Phase J: Admin Router (HTTP)

- [x] **Step 11** — Create `api/admin/router.py`
  - `admin_router = APIRouter()`
  - `GET /sources` → `get_sources_status()`
  - `POST /sources/{source_name}/refresh` → `trigger_refresh()` — HTTP 429 on rate limit, 409 on already-running
  - `GET /metrics` → `get_pipeline_metrics()`
  - `GET /review-queue` → `get_review_queue()`
  - `POST /signals/{signal_id}/override` → `submit_override()` — HTTP 204 on success, 422 on invalid label, 404 on unknown signal_id

---

### Phase K: Ingestion Router Update

- [x] **Step 12** — Create `api/ingestion/__init__.py`; MODIFY `api/ingestion/router.py`
  - Add `POST /index/{source_name}` endpoint (Q1=B):
    - Returns HTTP 202 immediately
    - Runs `KnowledgeIndexingService.index_for_source(source_name)` as `BackgroundTask`
    - Called by `EnrichmentService` after enrichment completes
  - Keep existing `POST /trigger/{source_name}` (manual ingestion trigger proxy to AdminService)

---

### Phase L: FastAPI App (COMP-17)

- [x] **Step 13** — Create `api/main.py`
  - `app = FastAPI(title="Innovaccer Product Copilot API", version="0.1.0")`
  - Middleware stack (outermost first): SecurityHeaders → StructuredLogging → RequestSizeLimit → CORSMiddleware
  - `@app.exception_handler(Exception)` global handler (DP-API-08, SECURITY-15)
  - `@app.on_event("startup")` — full startup sequence (LC-01): DB connect → Milvus connect → instantiate LLMService → instantiate knowledge layer components → instantiate QueryOrchestrationService + AdminService → load Jinja2 templates (DP-API-10, abort on missing)
  - Router mounts: `query_router` at `/query`, `admin_router` at `/admin`, `ingestion_router` at `/ingestion`
  - Static file serving for React build at `/` (production mode)
  - `GET /health` — liveness probe: `{"status": "ok"}`

---

### Phase M: Cross-Unit Modifications

- [x] **Step 14** — MODIFY `enrichment/enrichment_service.py`
  - Change `KNOWLEDGE_SERVICE_URL` default from `http://knowledge:8001` to `http://api:8000`
  - Change `_trigger_indexing()` endpoint path from `/index/{source_name}` to `/ingestion/index/{source_name}`

- [x] **Step 15** — MODIFY `docker-compose.yml`
  - Remove `knowledge` service (product-copilot-knowledge, port 8001)
  - Add `api` service (product-copilot-api, port 8000) per INF-API-01
  - Update `ingestion` service: `depends_on` → add `api: condition: service_started`; set `KNOWLEDGE_SERVICE_URL=http://api:8000`

- [x] **Step 16** — MODIFY `.env.example` — add UNIT-04 env vars (LLM_TIMEOUT_SEC, ALLOWED_ORIGINS, SYNTHESIS_TOP_K, ALERT_WEBHOOK_URL, QUERY_ERROR_ALERT_THRESHOLD, LOG_LEVEL, KNOWLEDGE_SERVICE_URL update)

- [x] **Step 17** — MODIFY `requirements.txt` — add `jinja2>=3.1.0` if not already present; verify `httpx`, `tenacity` present (from prior units or add)

---

### Phase N: Unit Tests

- [x] **Step 18** — Create `tests/unit/test_query_router.py`
  - Test `QueryRouter.route()`: high-confidence classification → correct UseCaseLabel; confidence < 0.5 → UNKNOWN; LLM parse failure → UNKNOWN
  - Mock `LLMService.classify_intent()`

- [x] **Step 19** — Create `tests/unit/test_query_service.py`
  - Test `QueryOrchestrationService.handle()`:
    - UNKNOWN intent → clarification response (empty citations)
    - Knowledge unavailable (all retries exhausted) → graceful response
    - LLM unavailable → graceful response
    - No search results → no-results response
    - Successful query → QueryResponse with citations + freshness warnings
    - Error rate counter: 3 failures fire webhook alert; counter clears after alert

- [x] **Step 20** — Create `tests/unit/test_query_handlers.py`
  - Test each handler's `build_filters()`: correct source_types per use case
  - Test `LostDealAnalysisHandler.pre_check()`: 0 deals → early response; < 3 deals → disclaimer injected; ≥ 3 → no disclaimer
  - Test `RoadmapGapDetectionHandler.post_process()`: > 10 gaps → pagination note appended
  - Test `RoadmapSynthesisHandler.post_process()`: unclassified count > 0 → footnote appended

- [x] **Step 21** — Create `tests/unit/test_admin_service.py`
  - Test `trigger_refresh()`: rate limit active → RefreshResult(status="rate_limited"); already running → RefreshResult(status="already_running"); success → RefreshResult(status="triggered")
  - Test `submit_override()`: invalid label → raises ValueError; valid label → DB write; second override on same signal → updates without error (BR-A05)
  - Test `get_pipeline_metrics()`: enrichment_rate < 0.8 → alert_level="warning"; < 0.6 → alert_level="critical"

- [x] **Step 22** — Create `tests/unit/test_middleware.py`
  - Test `SecurityHeadersMiddleware`: response includes all 4 required headers
  - Test `RequestSizeLimitMiddleware`: body > 1 MB → HTTP 413; body ≤ 1 MB → passes through
  - Test `StructuredLoggingMiddleware`: request body NOT in log output; method/path/status/duration ARE logged

---

### Phase O: Integration Tests

- [x] **Step 23** — Create `tests/integration/test_query_api.py`
  - `POST /query` with valid QueryRequest → HTTP 200 with QueryResponse structure
  - `POST /query` with blank query → HTTP 422
  - `POST /query` with query > 500 chars → HTTP 422
  - `GET /admin/sources` → HTTP 200 with list of AdminSourceStatus
  - `GET /admin/metrics` → HTTP 200 with PipelineMetrics
  - `POST /admin/sources/SALESFORCE/refresh` → HTTP 202 or 429
  - `GET /health` → HTTP 200 `{"status": "ok"}`
  - Uses FastAPI `TestClient` with mocked `app.state` services

---

### Phase P: Code Summary

- [x] **Step 24** — Create `aidlc-docs/construction/unit-04-query-api/code/code-summary.md`
  - List all created files with paths and descriptions
  - List all modified files with change descriptions
  - Story traceability: which step implements which story
  - Mark all 7 stories as implemented [x]

---

## Plan Summary

| Phase | Steps | Description |
|---|---|---|
| A | 1 | Package setup + utilities + custom exceptions |
| B | 2 | Middleware (security, logging, request size) |
| C | 3–4 | Pydantic schemas (query + admin) |
| D | 5 | Jinja2 prompt templates (5 files) |
| E | 6 | LLMService: add classify_intent() |
| F | 7 | Query handlers + QueryRouter (COMP-18) |
| G | 8 | QueryOrchestrationService / SVC-04 |
| H | 9 | Query HTTP router |
| I | 10 | AdminService (COMP-19) |
| J | 11 | Admin HTTP router |
| K | 12 | Ingestion router update (/ingestion/index) |
| L | 13 | FastAPI main.py (app entry point) |
| M | 14–17 | Cross-unit modifications (enrichment, docker-compose, .env.example, requirements.txt) |
| N | 18–22 | Unit tests (5 test files) |
| O | 23 | Integration tests |
| P | 24 | Code summary |

**Total**: 24 steps across 16 phases
**Stories covered**: STR-014, STR-016, STR-017, STR-018, STR-019, STR-020, STR-021 (+ STR-026 admin trigger)
