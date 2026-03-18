# NFR Requirements — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## 1. Performance Requirements

### NFR-P01 — End-to-End Query Latency Budget
- **Requirement**: Every `POST /query` request MUST complete within **30 seconds** from receipt to response delivery.
- **Enforcement**: A single 30s response timeout applied at the Uvicorn/FastAPI level (no per-stage sub-budgets).
- **Source**: STR-014 ("within 30 seconds"), STR-020 ("within 30 seconds"), Q1=A.
- **Failure behavior**: If 30s is exceeded, return HTTP 504 with: `{"error": "Request timed out. Please try again."}`.

### NFR-P02 — Knowledge Service Call Timeout
- **Requirement**: All HTTP calls from UNIT-04 to the knowledge module MUST time out after **10 seconds**.
- **Note**: Q15=B — API and knowledge service are combined into one container, so calls become direct Python function calls (no HTTP). The 10-second value remains applicable as a per-call logical timeout where appropriate (e.g., Milvus search within the knowledge module).
- **Source**: Q2=B.

### NFR-P03 — LLM Call Timeout (Unified)
- **Requirement**: Both the intent classification LLM call and the synthesis LLM call share the same timeout: `LLM_TIMEOUT_SEC` env var (default: **15 seconds**).
- **Rationale**: A single consistent timeout simplifies configuration. Both calls are made via the shared `LLMService._call_with_retry()`.
- **Source**: Q3=A.

---

## 2. Reliability Requirements

### NFR-R01 — Knowledge Module Retry Policy
- **Requirement**: If the knowledge module call fails (exception or error response), retry up to **2 times** with a **1-second fixed delay** between attempts (total max 3 attempts).
- **On exhaustion**: Return HTTP 200 with: `"Knowledge base temporarily unavailable. Please try again shortly."`
- **Source**: Q4=A.

### NFR-R02 — LLM Synthesis Retry Policy
- **Requirement**: If the LLM synthesis call fails (timeout, connection error, non-2xx response), retry **once immediately** (total 2 attempts, no delay).
- **Rationale**: LLM calls are expensive; a second immediate attempt covers transient API blips without adding 30s+ latency from a backoff.
- **On exhaustion**: Return HTTP 200 with: `"Unable to process your query at this time. Please try again later."`
- **Source**: Q5=A.

### NFR-R03 — No Graceful Shutdown
- **Requirement**: In-flight requests are dropped on container restart. Clients receive a connection reset.
- **Rationale**: PoC deployment; restart frequency is low; complexity of graceful shutdown not justified.
- **Source**: Q6=A.

### NFR-R04 — Error Rate Alerting Threshold
- **Requirement**: An alert is triggered only when **3 or more query failures** occur within any rolling **5-minute window**.
- **Implementation**: A sliding window counter in memory (resets on restart). When threshold is crossed, send a webhook alert to `ALERT_WEBHOOK_URL` (same env var as UNIT-01) with structured payload:
  ```json
  {
    "alert": "query_error_rate_threshold",
    "failure_count": 3,
    "window_minutes": 5,
    "timestamp": "<ISO8601>"
  }
  ```
- **Individual errors**: Logged at ERROR level; do NOT trigger a webhook alert below the threshold.
- **Source**: Q11=C.

---

## 3. Scalability Requirements

### NFR-S01 — Uvicorn Worker Configuration
- **Requirement**: Run with a **single Uvicorn worker process** (no `--workers` flag, or `--workers 1`).
- **Rationale**: PoC supports ≤ 20 concurrent users. FastAPI is async — a single worker handles concurrent I/O-bound requests via the event loop without multi-processing overhead.
- **Source**: Q7=A.

### NFR-S02 — No Back-Pressure Mechanism
- **Requirement**: No semaphore or concurrency limiter for LLM calls. Default Uvicorn TCP backlog handles queuing.
- **Rationale**: At ≤ 20 users, LLM API rate-limit overload is unlikely in PoC conditions. Adding back-pressure increases complexity without benefit.
- **Source**: Q8=A.

---

## 4. Observability Requirements

### NFR-O01 — Log Levels
- **Development**: `LOG_LEVEL=DEBUG` — all DEBUG, INFO, WARNING, ERROR logs emitted.
- **Production**: `LOG_LEVEL=INFO` — DEBUG logs suppressed.
- **Source**: Q9=A.

### NFR-O02 — Per-Request Stage Timing
- **Requirement**: For each query request, log at DEBUG level a structured timing record containing:
  ```json
  {
    "event": "query_timing",
    "query_hash": "<sha256 of query[:16]>",
    "use_case": "<determined use case>",
    "intent_classification_ms": <int>,
    "knowledge_retrieval_ms": <int>,
    "llm_synthesis_ms": <int>,
    "citation_validation_ms": <int>,
    "total_ms": <int>
  }
  ```
- **Note**: Query text MUST NOT appear in logs (SECURITY-03). Only a hash is logged for correlation.
- **Source**: Q10=A.

### NFR-O03 — Structured Request Logging (Middleware)
- **Requirement**: `StructuredLoggingMiddleware` logs every request at INFO level:
  ```json
  {
    "event": "request",
    "method": "POST",
    "path": "/query",
    "status_code": 200,
    "duration_ms": 4821
  }
  ```
- Query string parameters and request body MUST NOT be logged.

### NFR-O04 — Error Logging
- **Requirement**: LLM errors and knowledge module errors MUST be logged at ERROR level with:
  - Exception type and message
  - Stage where failure occurred (`intent_classification` | `knowledge_retrieval` | `llm_synthesis` | `citation_validation`)
  - No API keys, user query content, or stack traces in ERROR log messages (stack traces go to DEBUG).

---

## 5. Security Requirements

### NFR-SEC01 — Query Input Sanitization
- **Requirement**: Before including query text in a Jinja2 prompt template:
  1. Strip leading/trailing whitespace (already done by Pydantic validator).
  2. Strip ASCII control characters (chars with `ord < 32`, except newlines).
  3. Truncate to 500 characters (enforced by BR-Q01 before this point).
- **No additional escaping needed**: Jinja2 template uses `{{ query | e }}` auto-escape; `{` `}` in user input will not be interpreted as template syntax when passed as a variable (not injected into raw template string).
- **Source**: Q12=A.

### NFR-SEC02 — Admin Endpoint Access (PoC)
- **Requirement**: No additional access controls on `/admin/*` beyond the global no-auth PoC policy.
- **Note**: Admin routes are accessible to anyone on the internal network. This is an accepted PoC risk.
- **Post-PoC**: Add IP allowlist or token-based auth before production deployment.
- **Source**: Q13=A.

### NFR-SEC03 — HTTP Security Headers (inherited from SECURITY-04)
- All responses MUST include the mandatory headers defined in BR-SEC01 via `SecurityHeadersMiddleware`.

### NFR-SEC04 — Request Body Size Limit (inherited from SECURITY-05)
- Maximum request body: **1 MB** enforced by `RequestSizeLimitMiddleware`.

### NFR-SEC05 — CORS Policy (inherited from SECURITY-08)
- `ALLOWED_ORIGINS` env var controls allowed origins. Wildcard NOT permitted.

---

## 6. Container / Deployment Requirements

### NFR-D01 — Combined Container (API + Knowledge)
- **Requirement**: UNIT-04 (API) and UNIT-03 (knowledge service) run inside a **single Docker container** named `product-copilot-api`, exposed on port **8000**.
- **Impact**: Knowledge layer components (`HybridSearchEngine`, `CitationEngine`, `FreshnessTracker`, `MilvusIndexer`) are **imported directly** as Python modules — no HTTP inter-process calls.
- **The UNIT-03 FastAPI app on port 8001 is NOT started as a separate process** within this combined container.
- **Source**: Q15=B.

### NFR-D02 — External Dependencies (container still communicates with)
- PostgreSQL: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`
- Milvus: `MILVUS_HOST`, `MILVUS_PORT` (accessed via pymilvus from within the same container)
- Truefoundary LLM API: `TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY` (via httpx)
- Alert webhook: `ALERT_WEBHOOK_URL` (optional)
