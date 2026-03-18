# Logical Components — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Component Overview

```
+------------------------------------------------------------------+
|         product-copilot-api  (Docker container, port 8000)       |
|                                                                  |
|  +--------------------+    +-----------------------------+        |
|  |  FastAPI App       |    |  QueryOrchestrationService  |        |
|  |  (api/main.py)     |--->|  (api/query/query_service)  |        |
|  |                    |    |  - tenacity retry wrappers  |        |
|  |  Middleware Stack: |    |  - stage timing             |        |
|  |  SecurityHeaders   |    |  - error rate counter       |        |
|  |  StructuredLogging |    +----+--------+--------+------+        |
|  |  RequestSizeLimit  |         |        |        |               |
|  |  CORS              |         v        v        v               |
|  +--------------------+  HybridSearch  LLMSvc  Citation           |
|                          Engine        (llm/)  Engine             |
|  +--------------------+  (knowledge/)          (knowledge/)       |
|  |  AdminService      |                                           |
|  |  (api/admin/)      |         +---------------------------+     |
|  |  - rate limit dict |         |  FreshnessTracker         |     |
|  |  - metrics queries |         |  (knowledge/)             |     |
|  +--------------------+         +---------------------------+     |
|                                                                  |
|  +--------------------+    +-----------------------------+        |
|  |  AlertWebhookSvc   |    |  Jinja2 PromptTemplates     |        |
|  |  (shared, UNIT-01) |    |  PROMPT_TEMPLATES dict       |        |
|  +--------------------+    +-----------------------------+        |
+------------------------------------------------------------------+
            |                          |
     +------+------+          +--------+--------+
     | PostgreSQL  |          |     Milvus      |
     | (shared)    |          | (shared vector) |
     +-------------+          +-----------------+
                                       |
                              +--------+--------+
                              |  Truefoundary   |
                              |  LLM API        |
                              | (httpx, async)  |
                              +-----------------+
```

---

## LC-01: FastAPI Application (`api/main.py`)

**Purpose**: Entry point and middleware orchestration.

**NFR responsibilities**:
- Registers all middleware in correct order (outermost first): `SecurityHeadersMiddleware` → `StructuredLoggingMiddleware` → `RequestSizeLimitMiddleware` → `CORSMiddleware`
- Registers global `exception_handler` (DP-API-08)
- Loads all Jinja2 prompt templates on startup (DP-API-10) — fatal if any missing
- Initializes and stores singleton services in `app.state`:
  - `app.state.llm_service`
  - `app.state.search_engine`
  - `app.state.citation_engine`
  - `app.state.freshness_tracker`
  - `app.state.query_service`
  - `app.state.admin_service`

**Startup sequence**:
```
1. connect to PostgreSQL (via SQLAlchemy engine from db/base.py)
2. connect to Milvus (connections.connect() — same as DP-KNW-01 pattern)
3. instantiate LLMService (httpx.AsyncClient created, timeout set)
4. instantiate MilvusIndexer, HybridSearchEngine, CitationEngine, FreshnessTracker
5. instantiate QueryOrchestrationService, AdminService
6. load all Jinja2 prompt templates — abort on missing template
7. log "API startup complete"
```

---

## LC-02: QueryOrchestrationService (`api/query/query_service.py`)

**Purpose**: Full query pipeline owner (SVC-04).

**NFR components housed here**:
- `_classify_intent_with_retry()` — tenacity 2-attempt, no delay (DP-API-02)
- `_search_with_retry()` — tenacity 3-attempt, 1s fixed delay (DP-API-01)
- `_get_freshness_with_retry()` — tenacity 3-attempt, 1s fixed delay (DP-API-01)
- `_synthesize_with_retry()` — tenacity 2-attempt, no delay (DP-API-02)
- `_record_failure_and_check_alert()` — rolling deque counter (DP-API-03)
- `handle()` — stage timing instrumentation (DP-API-04)

**Failure handling matrix**:

| Failure point | Retry | Post-retry response |
|---|---|---|
| Intent classification (LLM) | 1 immediate retry | Clarification response or LLM unavailable message |
| Knowledge search | 2 retries, 1s delay | "Knowledge base temporarily unavailable" |
| Freshness check | 2 retries, 1s delay | Proceed without freshness warnings (log WARNING) |
| LLM synthesis | 1 immediate retry | "Unable to process your query" |
| Citation validation | No retry (DB call) | Proceed with `available=False` for missing sources |

---

## LC-03: SecurityHeadersMiddleware (`api/middleware/security_headers.py`)

**Purpose**: Inject mandatory HTTP security headers on every response (DP-API-05).
**NFR**: SECURITY-04 compliance.
**Layer**: Outermost middleware — applied after all inner middleware complete.

---

## LC-04: StructuredLoggingMiddleware (`api/middleware/logging_middleware.py`)

**Purpose**: Log each request's method, path, status, duration at INFO level (DP-API-06).
**NFR**: SECURITY-03 compliance. Never logs query body or parameters.
**Layer**: Second middleware — wraps all inner processing.

---

## LC-05: RequestSizeLimitMiddleware (`api/middleware/request_size.py`)

**Purpose**: Reject requests with body > 1 MB (DP-API-07).
**NFR**: SECURITY-05 compliance.
**Layer**: Third middleware — checks size before routing to handlers.

---

## LC-06: AdminService (`api/admin/admin_service.py`)

**Purpose**: All admin operations: source status, manual refresh, metrics, override queue.

**NFR components housed here**:
- `_manual_trigger_times: dict[str, datetime]` — in-memory rate limit store (NFR-A01)
- `get_pipeline_metrics()` — queries PostgreSQL + Milvus stats; includes `alert_level` field (NFR-A04)

**Rate limit check logic** (DP consistent with BR-A01):
```python
def _is_rate_limited(self, source_name: str) -> tuple[bool, int]:
    """Returns (is_limited, seconds_remaining)."""
    last = self._manual_trigger_times.get(source_name)
    if last:
        elapsed = (datetime.utcnow() - last).total_seconds()
        if elapsed < 600:
            return True, int(600 - elapsed)
    return False, 0
```

---

## LC-07: AlertWebhookService (shared, from UNIT-01)

**Purpose**: POST structured alert payloads to `ALERT_WEBHOOK_URL`.
**Reuse**: Same service instance as used in UNIT-01 ingestion alerts.
**Used by**: `QueryOrchestrationService._record_failure_and_check_alert()` (DP-API-03).

---

## LC-08: Jinja2 Prompt Template Cache (`PROMPT_TEMPLATES` dict in `api/main.py`)

**Purpose**: Module-level dict holding pre-loaded `jinja2.Template` objects for all 5 use cases.
**NFR**: Templates loaded once at startup (DP-API-10); zero I/O per request.
**Accessed by**: `QueryOrchestrationService` via `app.state` or module import.

---

## LC-09: Knowledge Layer Components (direct imports, UNIT-03)

**Purpose**: Semantic search, citation generation, freshness reads — accessed as direct Python calls (no HTTP) since API and knowledge service share one container (TSD-04).

**Instances created at startup and stored in `app.state`**:
- `HybridSearchEngine` — `app.state.search_engine`
- `CitationEngine` — `app.state.citation_engine`
- `FreshnessTracker` — `app.state.freshness_tracker`

---

## Env Var Summary for UNIT-04

| Variable | Default | Used by |
|---|---|---|
| `LLM_TIMEOUT_SEC` | `15` | LLMService (httpx timeout) |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | CORSMiddleware |
| `SYNTHESIS_TOP_K` | `20` | QueryOrchestrationService |
| `ALERT_WEBHOOK_URL` | (none — optional) | AlertWebhookService |
| `QUERY_ERROR_ALERT_THRESHOLD` | `3` | QueryOrchestrationService |
| `LOG_LEVEL` | `INFO` | FastAPI logging config |
| `MILVUS_HOST` | `localhost` | MilvusIndexer (via UNIT-03) |
| `MILVUS_PORT` | `19530` | MilvusIndexer (via UNIT-03) |
| `TRUEFOUNDRY_BASE_URL` | (required) | LLMService |
| `TRUEFOUNDRY_API_KEY` | (required) | LLMService |
