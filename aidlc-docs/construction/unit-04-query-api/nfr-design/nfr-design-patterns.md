# NFR Design Patterns — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## DP-API-01: Knowledge Module Retry via `tenacity` (Q1=A, NFR-R01)

**Requirement**: Retry knowledge module calls up to 2 times with 1-second fixed delay on failure.
**Decision**: Wrap knowledge layer calls in `QueryOrchestrationService` using `tenacity` `@retry` decorator with `wait_fixed(1)` and `stop_after_attempt(3)` (= 1 initial attempt + 2 retries).

```python
# api/query/query_service.py

from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type

class QueryOrchestrationService:

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_fixed(1),
        retry=retry_if_exception_type((Exception,)),
        reraise=True,
    )
    def _search_with_retry(self, query: str, filters: SearchFilters) -> list[SearchResult]:
        """Call HybridSearchEngine.search() with 2-retry/1s-delay policy."""
        return self.search_engine.search(query=query, filters=filters, top_k=SYNTHESIS_TOP_K)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_fixed(1),
        retry=retry_if_exception_type((Exception,)),
        reraise=True,
    )
    def _get_freshness_with_retry(self, source_names: list[str]) -> list[FreshnessStatus]:
        """Call FreshnessTracker.get_all_freshness() with retry."""
        return self.freshness_tracker.get_all_freshness()
```

On retry exhaustion: `reraise=True` propagates the exception to the main `handle()` method, which catches it and returns the graceful HTTP 200 error response.

---

## DP-API-02: LLM Synthesis Retry via `tenacity` (Q1=A, NFR-R02)

**Requirement**: Retry LLM synthesis once immediately (total 2 attempts, no delay) on timeout or API error.
**Decision**: Apply `tenacity` with `stop_after_attempt(2)` and `wait_none()` to the synthesis call.

```python
# api/query/query_service.py

from tenacity import retry, stop_after_attempt, wait_none, retry_if_exception_type
import httpx

class QueryOrchestrationService:

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_none(),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError)),
        reraise=True,
    )
    async def _synthesize_with_retry(self, prompt: str, context_turns: list[str]) -> SynthesisResponse:
        """Call LLMService.synthesize() with 1-immediate-retry policy."""
        return await self.llm_service.synthesize(prompt=prompt, context_turns=context_turns)
```

**Separate retry policy from routing**:
```python
    @retry(
        stop=stop_after_attempt(2),
        wait=wait_none(),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        reraise=True,
    )
    async def _classify_intent_with_retry(self, query: str) -> IntentClassificationResult:
        """Call LLMService.classify_intent() — same timeout, same retry count."""
        return await self.llm_service.classify_intent(query=query)
```

---

## DP-API-03: Rolling Error Rate Counter in QueryOrchestrationService (Q2=A, NFR-R04)

**Requirement**: Alert via webhook when 3+ query failures occur in any rolling 5-minute window.
**Decision**: `QueryOrchestrationService` owns an in-memory `collections.deque` of failure timestamps. Checked and updated each time a query fails after all retries are exhausted.

```python
# api/query/query_service.py

import collections
from datetime import datetime, timedelta

ALERT_WINDOW_MINUTES = 5
ALERT_THRESHOLD      = int(os.getenv("QUERY_ERROR_ALERT_THRESHOLD", "3"))

class QueryOrchestrationService:

    def __init__(self, ...):
        ...
        self._failure_timestamps: collections.deque[datetime] = collections.deque()
        self._alert_service = AlertWebhookService()  # reuse from UNIT-01

    def _record_failure_and_check_alert(self) -> None:
        """Record a query failure timestamp and fire a webhook if threshold exceeded."""
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=ALERT_WINDOW_MINUTES)

        # Evict timestamps outside the rolling window
        while self._failure_timestamps and self._failure_timestamps[0] < cutoff:
            self._failure_timestamps.popleft()

        self._failure_timestamps.append(now)

        if len(self._failure_timestamps) >= ALERT_THRESHOLD:
            self._alert_service.notify(
                alert_type="query_error_rate_threshold",
                payload={
                    "failure_count": len(self._failure_timestamps),
                    "window_minutes": ALERT_WINDOW_MINUTES,
                    "timestamp": now.isoformat() + "Z",
                },
            )
            # Clear after firing to avoid continuous re-alerting per request
            self._failure_timestamps.clear()
```

**Integration in `handle()` main flow**:
```python
    async def handle(self, request: QueryRequest) -> QueryResponse:
        try:
            ...
        except KnowledgeUnavailableError:
            self._record_failure_and_check_alert()
            return _graceful_knowledge_error_response()
        except LLMUnavailableError:
            self._record_failure_and_check_alert()
            return _graceful_llm_error_response()
```

**Note**: Counter resets on container restart (PoC acceptable per NFR-R03).

---

## DP-API-04: Per-Request Stage Timing via `time.perf_counter()` (NFR-O02)

**Requirement**: Log stage-level timing at DEBUG for each query (intent classification, retrieval, synthesis, citations, total).
**Decision**: Use `time.perf_counter()` brackets in `QueryOrchestrationService.handle()`, consistent with DP-KNW-06.

```python
# api/query/query_service.py

import time, hashlib

async def handle(self, request: QueryRequest) -> QueryResponse:
    t_start = time.perf_counter()
    query_hash = hashlib.sha256(request.query.encode()).hexdigest()[:16]

    # Step 1: Intent classification
    t0 = time.perf_counter()
    intent = await self._classify_intent_with_retry(request.query)
    t1 = time.perf_counter()

    # Step 2: Knowledge retrieval
    results = await self._search_with_retry(request.query, filters)
    t2 = time.perf_counter()

    # Step 3: LLM synthesis
    synthesis = await self._synthesize_with_retry(prompt, context_turns)
    t3 = time.perf_counter()

    # Step 4: Citation validation
    citation_bundle = self.citation_engine.build_citations(results)
    t4 = time.perf_counter()

    # Step 5: Freshness check
    freshness = self._get_freshness_with_retry(source_names)
    t5 = time.perf_counter()

    self.logger.debug(
        "query_timing query_hash=%s use_case=%s "
        "intent_ms=%.0f retrieval_ms=%.0f synthesis_ms=%.0f "
        "citations_ms=%.0f freshness_ms=%.0f total_ms=%.0f",
        query_hash, intent.use_case.value,
        (t1-t0)*1000, (t2-t1)*1000, (t3-t2)*1000,
        (t4-t3)*1000, (t5-t4)*1000, (t5-t_start)*1000,
    )

    return _assemble_response(synthesis, citation_bundle, freshness, intent.use_case)
```

**Security**: Only `query_hash` (first 16 hex chars of SHA-256) is logged — never raw query text (SECURITY-03).

---

## DP-API-05: Security Headers Middleware (SECURITY-04)

**Requirement**: Every response MUST include X-Frame-Options, X-Content-Type-Options, HSTS, CSP headers.
**Decision**: `SecurityHeadersMiddleware` injected as a Starlette `BaseHTTPMiddleware` — applies unconditionally to every response.

```python
# api/middleware/security_headers.py

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        return response
```

---

## DP-API-06: Structured Request Logging Middleware (SECURITY-03)

**Requirement**: Log every request: method, path, status code, duration. No query body or parameters logged.
**Decision**: `StructuredLoggingMiddleware` as a Starlette `BaseHTTPMiddleware`.

```python
# api/middleware/logging_middleware.py

import time
from starlette.middleware.base import BaseHTTPMiddleware

class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        t_start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - t_start) * 1000

        logger.info(
            "request method=%s path=%s status=%d duration_ms=%.0f",
            request.method,
            request.url.path,   # path only — no query string, no body
            response.status_code,
            duration_ms,
        )
        return response
```

---

## DP-API-07: Request Size Limit Middleware (SECURITY-05)

**Requirement**: Reject requests with body > 1 MB.
**Decision**: `RequestSizeLimitMiddleware` reads `Content-Length` header. If absent and body exceeds 1 MB during streaming, returns HTTP 413.

```python
# api/middleware/request_size.py

MAX_BODY_BYTES = 1 * 1024 * 1024  # 1 MB

class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_BYTES:
            return Response(
                content='{"error": "Request body too large. Maximum size is 1 MB."}',
                status_code=413,
                media_type="application/json",
            )
        return await call_next(request)
```

---

## DP-API-08: Global Error Handler (SECURITY-15)

**Requirement**: Unhandled exceptions must not expose stack traces to clients. Log server-side at ERROR level.
**Decision**: FastAPI `@app.exception_handler(Exception)` catches all unhandled exceptions.

```python
# api/main.py

@app.exception_handler(Exception)
async def global_error_handler(request: Request, exc: Exception):
    logger.error(
        "Unhandled exception path=%s: %s",
        request.url.path,
        sanitize_error(exc),
        exc_info=True,   # stack trace to log only
    )
    return JSONResponse(
        status_code=500,
        content={"error": "An unexpected error occurred."},
    )
```

---

## DP-API-09: Sanitize Error Helper (Reuse from UNIT-01/02/03)

**Requirement**: SECURITY-15 — error messages in logs must not contain secrets or stack traces inline.
**Decision**: Import `sanitize_error()` from shared utils (or define once in `api/utils.py`).

```python
# api/utils.py

def sanitize_error(exc: Exception) -> str:
    """Return '{ExcType}: {first 200 chars of message}'. No stack trace in the string."""
    return f"{type(exc).__name__}: {str(exc)[:200]}"
```

---

## DP-API-10: Jinja2 Template Load-Once at Startup

**Requirement**: Prompt templates loaded from `llm/prompts/*.j2` once at startup into memory. Never reloaded per request.
**Decision**: FastAPI startup event populates a module-level `PROMPT_TEMPLATES` dict; failure to load any required template is a fatal startup error.

```python
# api/main.py

from jinja2 import Environment, FileSystemLoader, TemplateNotFound

REQUIRED_TEMPLATES = [
    "intent_classification", "roadmap_synthesis",
    "gap_detection", "lost_deal_analysis", "executive_insights",
]
_jinja_env = Environment(
    loader=FileSystemLoader("llm/prompts"),
    autoescape=True,   # auto-escape user input interpolated into templates
)
PROMPT_TEMPLATES: dict[str, Any] = {}

@app.on_event("startup")
async def load_prompt_templates():
    for name in REQUIRED_TEMPLATES:
        try:
            PROMPT_TEMPLATES[name] = _jinja_env.get_template(f"{name}.j2")
        except TemplateNotFound:
            logger.critical("Required prompt template missing: %s.j2 — aborting startup", name)
            raise SystemExit(1)
    logger.info("Loaded %d prompt templates", len(PROMPT_TEMPLATES))
```
