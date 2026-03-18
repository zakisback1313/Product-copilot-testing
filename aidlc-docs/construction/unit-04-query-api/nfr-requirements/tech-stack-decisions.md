# Tech Stack Decisions — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Decision Summary

| # | Concern | Decision | Rationale |
|---|---|---|---|
| TSD-01 | API framework | FastAPI (async) | Confirmed from requirements + Application Design |
| TSD-02 | HTTP server | Uvicorn, 1 worker | Single worker sufficient for ≤ 20 PoC users |
| TSD-03 | Async HTTP client | `httpx` (AsyncClient) | Used for LLM API calls; already in requirements.txt |
| TSD-04 | Knowledge layer integration | Direct Python import (no HTTP) | API + knowledge combined into one container (Q15=B) |
| TSD-05 | Prompt templating | Jinja2 | Supports variable substitution; loaded once at startup |
| TSD-06 | Input validation | Pydantic v2 (FastAPI built-in) | Validated at API boundary via QueryRequest model |
| TSD-07 | Dependency injection | FastAPI `Depends()` | Inject shared services (LLMService, AdminService) per-request |
| TSD-08 | Container | Single Docker container (`product-copilot-api`) | Combined API + knowledge service, port 8000 |
| TSD-09 | LLM client | Shared `LLMService` from `llm/llm_service.py` | Reused across all units |
| TSD-10 | Alert delivery | Webhook via `httpx` to `ALERT_WEBHOOK_URL` | Consistent with UNIT-01 alerting pattern |

---

## TSD-01: FastAPI (Async)

- **Technology**: FastAPI 0.x (latest stable)
- **Reason**: Async-native, OpenAPI docs auto-generated, Pydantic integration, fast I/O for concurrent LLM + knowledge calls
- **Alternatives considered**: Flask (sync, slower for I/O-bound workloads at concurrency)
- **Status**: Confirmed — carried from Application Design

---

## TSD-02: Uvicorn, Single Worker

- **Technology**: Uvicorn with `--workers 1`
- **Configuration**:
  ```
  uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
  ```
- **Reason**: PoC load (≤ 20 users). FastAPI's async event loop handles concurrent requests without multi-processing. Single worker avoids in-memory state conflicts (error rate counter, admin rate limit dict).
- **Post-PoC path**: Scale to `--workers 4` or deploy behind gunicorn with uvicorn workers.

---

## TSD-03: `httpx` AsyncClient (for LLM API calls)

- **Technology**: `httpx` (already in `requirements.txt` from UNIT-03)
- **Usage**: All calls to the Truefoundary LLM API (classification, synthesis, embedding) are made asynchronously via a shared `httpx.AsyncClient` instance initialized at startup.
- **Timeout**: `httpx.Timeout(LLM_TIMEOUT_SEC)` applied to every call.
- **NOT used for**: Knowledge layer calls — these are direct Python function calls (see TSD-04).

---

## TSD-04: Direct Python Import for Knowledge Layer

- **Decision**: UNIT-04 (API) and UNIT-03 (knowledge service) run in the **same Docker container**. The knowledge layer is accessed via direct Python imports, not HTTP.
- **Impact on UNIT-03 design**: The knowledge service FastAPI app (`knowledge/main.py` on port 8001) is **not started** in the combined container. The individual knowledge classes are imported and instantiated directly.

### Import pattern in api/query/query_service.py:
```python
from knowledge.search import HybridSearchEngine
from knowledge.citation_engine import CitationEngine
from knowledge.freshness_tracker import FreshnessTracker
from knowledge.indexer import MilvusIndexer
```

### Service initialization at startup:
```python
@app.on_event("startup")
async def startup_event():
    app.state.milvus_indexer = MilvusIndexer(host=MILVUS_HOST, port=MILVUS_PORT)
    app.state.search_engine = HybridSearchEngine(llm_service=..., milvus_indexer=app.state.milvus_indexer)
    app.state.citation_engine = CitationEngine(db_session=...)
    app.state.freshness_tracker = FreshnessTracker(db_session=...)
```

- **Retry logic (NFR-R01)**: Applied as a wrapper around knowledge function calls, catching exceptions and retrying up to 2 times with 1s delay.
- **Consistency note**: The functional design (Q5=A) specified an HTTP client. That decision is superseded by the Q15=B infrastructure decision. The separation of concerns is preserved at the code level (distinct modules); only the deployment boundary changes.

---

## TSD-05: Jinja2 Prompt Templating

- **Technology**: `jinja2` (already in requirements.txt if not, add it)
- **Template files**:
  ```
  llm/prompts/
  ├── intent_classification.j2
  ├── roadmap_synthesis.j2
  ├── gap_detection.j2
  ├── lost_deal_analysis.j2
  └── executive_insights.j2
  ```
- **Loading**: All templates loaded once at FastAPI startup into a module-level `PROMPT_TEMPLATES: dict[str, Template]` dict.
- **Rendering**: `template.render(query=query, context_chunks=chunks, ...)` — user input passed as a named variable, never interpolated into the raw template string.
- **Security**: Jinja2 auto-escaping prevents template injection from user-supplied query text.

---

## TSD-06: Pydantic v2 Input Validation

- **Technology**: Pydantic v2 (bundled with FastAPI)
- **Validators applied on `QueryRequest`**:
  - `query`: `min_length=1`, `max_length=500`, `strip_whitespace=True`
  - `date_range`: custom validator ensuring `start_date <= end_date`
- **Automatic behavior**: FastAPI returns HTTP 422 Unprocessable Entity with field-level error detail for any Pydantic validation failure.

---

## TSD-07: FastAPI Dependency Injection

- **Pattern**: Shared singleton services (LLMService, AdminService, QueryOrchestrationService) are initialized at startup and injected via `Depends()`.
- **Example**:
  ```python
  def get_query_service(request: Request) -> QueryOrchestrationService:
      return request.app.state.query_service

  @router.post("/")
  async def submit_query(body: QueryRequest, svc: QueryOrchestrationService = Depends(get_query_service)):
      return await svc.handle(body)
  ```

---

## TSD-08: Docker Container

- **Image**: Built from `docker/Dockerfile.backend` (shared with other backend units)
- **Container name**: `product-copilot-api`
- **Port**: `8000:8000`
- **Includes**: All backend packages (`ingestion/`, `enrichment/`, `knowledge/`, `llm/`, `api/`, `db/`)
- **Entry point**: `uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1`
- **Note**: The knowledge service container (`product-copilot-knowledge` on port 8001) defined in UNIT-03 infrastructure is **removed from docker-compose.yml**. The combined `product-copilot-api` container replaces both.

---

## TSD-09: Shared LLMService

- **Module**: `llm/llm_service.py` (COMP-13) — unchanged from UNIT-01/02/03
- **New methods used by UNIT-04**:
  - `classify_intent(query: str) -> IntentClassificationResponse` (new — for QueryRouter)
  - `synthesize(prompt: str, context_turns: list[str]) -> SynthesisResponse` (already defined)
- **Retry**: `_call_with_retry()` handles 1 immediate retry (Q5=A) for synthesis calls.
- **Timeout**: `httpx.Timeout(LLM_TIMEOUT_SEC)` — read from env var at initialization.

---

## TSD-10: Webhook Alerting

- **Technology**: `httpx` POST to `ALERT_WEBHOOK_URL`
- **Trigger**: Rolling 5-minute error counter reaches 3 failures (NFR-R04)
- **Counter implementation**: In-memory `deque` storing timestamps of recent failures, evicting entries older than 5 minutes on each check.
- **Consistent with**: UNIT-01 alerting pattern.

---

## Environment Variables — UNIT-04 Additions

| Variable | Default | Description |
|---|---|---|
| `LLM_TIMEOUT_SEC` | `15` | Timeout (seconds) for all LLM API calls (routing + synthesis) |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated CORS allowed origins |
| `SYNTHESIS_TOP_K` | `20` | Number of search result chunks passed to LLM synthesis |
| `ALERT_WEBHOOK_URL` | (none) | Webhook URL for query error rate alerts (optional) |
| `QUERY_ERROR_ALERT_THRESHOLD` | `3` | Number of failures in 5 min before alert fires |

*All other env vars (DB, Milvus, LLM credentials) inherited from UNIT-01/02/03.*
