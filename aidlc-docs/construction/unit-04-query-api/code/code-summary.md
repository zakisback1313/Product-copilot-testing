# Code Summary — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Code Generation (Part 2: Complete)

---

## Files Created

| File | Description |
|---|---|
| `api/__init__.py` | Package init |
| `api/utils.py` | `sanitize_error()`, custom exceptions (`KnowledgeUnavailableError`, `LLMUnavailableError`, `QueryValidationError`), `get_logger()` re-export |
| `api/middleware/__init__.py` | Middleware package init |
| `api/middleware/security_headers.py` | `SecurityHeadersMiddleware` — X-Frame-Options, X-Content-Type-Options, HSTS, CSP (DP-API-05) |
| `api/middleware/logging_middleware.py` | `StructuredLoggingMiddleware` — method/path/status/duration_ms at INFO; no body logged (DP-API-06) |
| `api/middleware/request_size.py` | `RequestSizeLimitMiddleware` — rejects body > 1 MB with HTTP 413 (DP-API-07) |
| `api/query/__init__.py` | Query sub-package init |
| `api/query/schemas.py` | Pydantic v2 schemas: `QueryRequest`, `QueryResponse`, `DateRange`, `Citation`, `FreshnessWarning`, `UseCaseLabel`, `IntentClassificationResult`, `SearchChunk` |
| `api/query/handlers.py` | `QueryRouter`, `RoadmapSynthesisHandler`, `RoadmapGapDetectionHandler`, `LostDealAnalysisHandler`, `ExecutiveInsightHandler`, `HANDLER_MAP` (COMP-18) |
| `api/query/query_service.py` | `QueryOrchestrationService` (SVC-04) — 9-step pipeline, retry wrappers, rolling error counter, alert webhook |
| `api/query/router.py` | `query_router` — `POST /` → `/query/` HTTP route |
| `api/admin/__init__.py` | Admin sub-package init |
| `api/admin/schemas.py` | Pydantic v2 schemas: `AdminSourceStatus`, `PipelineMetrics`, `RefreshResult`, `ReviewQueueItem`, `ClassificationOverrideRequest` |
| `api/admin/admin_service.py` | `AdminService` (COMP-19) — 5 admin operations, in-memory rate limiter |
| `api/admin/router.py` | `admin_router` — 5 admin HTTP routes |
| `api/ingestion/__init__.py` | Ingestion sub-package init |
| `api/ingestion/router.py` | `ingestion_router` — `POST /trigger/{source_name}` + `POST /index/{source_name}` (BackgroundTask) |
| `api/main.py` | `FastAPI` app (COMP-17) — middleware stack, startup event (LC-01), router mounts, global exception handler |
| `llm/prompts/intent_classification.j2` | Intent classification prompt — returns JSON `{use_case, confidence, reasoning}` |
| `llm/prompts/roadmap_synthesis.j2` | UC-01 roadmap themes synthesis prompt |
| `llm/prompts/gap_detection.j2` | UC-02 gap detection prompt — specific demand + all-gaps modes |
| `llm/prompts/lost_deal_analysis.j2` | UC-03 lost deal analysis prompt — includes disclaimer + trend instructions |
| `llm/prompts/executive_insights.j2` | UC-04 executive brief prompt — 3 mandatory sections |
| `tests/unit/api/__init__.py` | Unit test package init |
| `tests/unit/api/test_query_router.py` | 6 unit tests for `QueryRouter` |
| `tests/unit/api/test_query_service.py` | 7 unit tests for `QueryOrchestrationService` |
| `tests/unit/api/test_query_handlers.py` | 12 unit tests for all 4 use-case handlers |
| `tests/unit/api/test_admin_service.py` | 10 unit tests for `AdminService` |
| `tests/unit/api/test_middleware.py` | 5 unit tests for all 3 middleware components |
| `tests/integration/__init__.py` | Integration test package init |
| `tests/integration/test_query_api.py` | 9 integration tests covering HTTP contract for `/query`, `/admin`, `/health` |

---

## Files Modified

| File | Change |
|---|---|
| `llm/llm_service.py` | Added `classify_intent()` method (LLM-based intent classification with JSON parsing + fallback); added `synthesize()` method (delegates to `complete()`); added module-level Jinja2 template cache for intent template |
| `enrichment/enrichment_service.py` | Step 14: `KNOWLEDGE_SERVICE_URL` default changed `http://knowledge:8001` → `http://api:8000`; `_trigger_indexing()` endpoint path changed `/index/{source_name}` → `/ingestion/index/{source_name}` (INF-API-03) |
| `docker-compose.yml` | Step 15: Removed `knowledge` service (product-copilot-knowledge, port 8001); Added `api` service (product-copilot-api, port 8000, `docker/Dockerfile.backend`); Updated `ingestion` service: `KNOWLEDGE_SERVICE_URL=http://api:8000`, `depends_on` → `api: condition: service_started` |
| `.env.example` | Step 16: Updated `KNOWLEDGE_SERVICE_URL=http://api:8000`; Added: `LLM_TIMEOUT_SEC`, `QUERY_OVERALL_TIMEOUT_SEC`, `SYNTHESIS_TOP_K`, `QUERY_ERROR_ALERT_THRESHOLD`, `ALLOWED_ORIGINS`, `INGESTION_SERVICE_URL` |
| `requirements.txt` | Step 17: Added `jinja2>=3.1.0` |

---

## Story Traceability

| Story | Title | Implemented By |
|---|---|---|
| [x] STR-014 | Roadmap Signal Synthesis (UC-01) | `RoadmapSynthesisHandler`, `QueryOrchestrationService`, `POST /query`, `roadmap_synthesis.j2` |
| [x] STR-016 | Gap Detection — specific demand (UC-02) | `RoadmapGapDetectionHandler`, `gap_detection.j2` |
| [x] STR-017 | Gap Detection — all gaps summary (UC-02) | `RoadmapGapDetectionHandler.post_process()` (gap_count pagination), `gap_detection.j2` (show_all_gaps mode) |
| [x] STR-018 | Lost Deal Analysis (UC-03) | `LostDealAnalysisHandler`, `lost_deal_analysis.j2` |
| [x] STR-019 | Lost deal trends over time (UC-03) | `LostDealAnalysisHandler`, `lost_deal_analysis.j2` (trend_analysis mode) |
| [x] STR-020 | Executive Insight Brief (UC-04) | `ExecutiveInsightHandler`, `executive_insights.j2` |
| [x] STR-021 | QoQ complaint theme trends (UC-04) | `ExecutiveInsightHandler`, `executive_insights.j2` |
| [x] STR-026 | Manual refresh trigger | `AdminService.trigger_refresh()`, `POST /admin/sources/{source_name}/refresh` |

---

## Key Design Decisions Implemented

| Decision | Implementation |
|---|---|
| Q15=B: Combined container | `product-copilot-knowledge` removed; knowledge layer via direct Python imports in `api/main.py` startup |
| Q1=B: Indexing endpoint path | `POST /ingestion/index/{source_name}` in `api/ingestion/router.py` (BackgroundTask) |
| DP-API-10: Template load-once | `_load_templates()` in `main.py` runs at startup; aborts if any template missing |
| DP-API-03: Rolling error counter | `deque[datetime]` in `QueryOrchestrationService`; 5-min window; alert fires at threshold then clears |
| NFR-R01: Knowledge retry | tenacity `stop_after_attempt(3)`, `wait_fixed(1)` in `_search_with_retry()` and `_get_freshness_with_retry()` |
| NFR-R02: LLM retry | tenacity `stop_after_attempt(2)`, `wait_none()` in `_synthesize_with_retry()` and `QueryRouter._classify_with_retry()` |
| BR-A04: Alert levels | `< 60%` → critical, `60–79%` → warning, `≥ 80%` → ok in `AdminService.get_pipeline_metrics()` |
| SECURITY-03: No body logging | `StructuredLoggingMiddleware` logs only method/path/status/duration_ms |
| SECURITY-15: Error sanitisation | `sanitize_error()` in global exception handler; truncates to 200 chars, type name only |
