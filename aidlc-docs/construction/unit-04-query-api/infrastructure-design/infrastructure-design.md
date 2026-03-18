# Infrastructure Design — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Infrastructure Summary

| Component | Infrastructure Mapping | Notes |
|---|---|---|
| FastAPI app + all query/admin/ingestion routes | **New container** `product-copilot-api` port 8000 | Replaces UNIT-03's `product-copilot-knowledge` (removed) |
| Knowledge layer (HybridSearchEngine, CitationEngine, FreshnessTracker, MilvusIndexer) | **Direct Python import** inside `product-copilot-api` | No separate process; no HTTP hop |
| LLM calls (routing + synthesis + embeddings) | `httpx.AsyncClient` → Truefoundary API (external) | `TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY` env vars |
| PostgreSQL (admin metrics, enrichment overrides, freshness reads) | `product-copilot-postgres` (shared, already running) | No new tables required |
| Milvus (stats endpoint for admin metrics) | `product-copilot-milvus` (shared, already running) | Accessed via `MilvusIndexer.get_collection_stats()` |
| Configuration / secrets | `.env` at repo root | New UNIT-04 env vars added to `.env.example` |

---

## INF-API-01: `product-copilot-api` Container (Combined API + Knowledge)

**Replaces**: `product-copilot-knowledge` (UNIT-03, port 8001) — that container is **removed**.

- **Container name**: `product-copilot-api`
- **Port**: `8000` (host-exposed for browser access)
- **Entry point**: `uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1`
- **Includes all backend packages**: `api/`, `knowledge/`, `enrichment/`, `ingestion/`, `llm/`, `db/`

### docker-compose service fragment:

```yaml
  api:
    build:
      context: .
      dockerfile: docker/Dockerfile.backend
    container_name: product-copilot-api
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      - TRUEFOUNDRY_BASE_URL=${TRUEFOUNDRY_BASE_URL}
      - TRUEFOUNDRY_API_KEY=${TRUEFOUNDRY_API_KEY}
      - DB_HOST=postgres
      - DB_PORT=5432
      - DB_NAME=${POSTGRES_DB}
      - DB_USER=${POSTGRES_USER}
      - DB_PASSWORD=${POSTGRES_PASSWORD}
      - MILVUS_HOST=milvus
      - MILVUS_PORT=19530
      - ALLOWED_ORIGINS=${ALLOWED_ORIGINS:-http://localhost:3000}
      - LLM_TIMEOUT_SEC=${LLM_TIMEOUT_SEC:-15}
      - SYNTHESIS_TOP_K=${SYNTHESIS_TOP_K:-20}
      - ALERT_WEBHOOK_URL=${ALERT_WEBHOOK_URL:-}
      - QUERY_ERROR_ALERT_THRESHOLD=${QUERY_ERROR_ALERT_THRESHOLD:-3}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
    depends_on:
      postgres:
        condition: service_healthy
      milvus:
        condition: service_started
    networks:
      - product-copilot-network
    command: uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
```

---

## INF-API-02: Dockerfile (Shared Backend Dockerfile)

UNIT-04 reuses `docker/Dockerfile.backend` defined in UNIT-01. No changes needed to the Dockerfile — it already copies all backend packages including `knowledge/` and `api/`.

```dockerfile
# docker/Dockerfile.backend  (unchanged from UNIT-01)
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY db/         ./db/
COPY ingestion/  ./ingestion/
COPY enrichment/ ./enrichment/
COPY knowledge/  ./knowledge/
COPY llm/        ./llm/
COPY api/        ./api/
```

---

## INF-API-03: UNIT-03 Container Removal + EnrichmentService Update

### Removed from docker-compose.yml:
```yaml
# REMOVED — product-copilot-knowledge (port 8001) is no longer a separate container.
# Its logic runs inside product-copilot-api.
```

### EnrichmentService update (`enrichment/enrichment_service.py`):

The `KNOWLEDGE_SERVICE_URL` env var default changes from `http://knowledge:8001` to `http://api:8000`, and the endpoint path changes from `/index/{source_name}` to `/ingestion/index/{source_name}` (Q1=B).

```python
# enrichment/enrichment_service.py  — updated from UNIT-03 INF-KNW-03

KNOWLEDGE_SERVICE_URL = os.environ.get("KNOWLEDGE_SERVICE_URL", "http://api:8000")

def _trigger_indexing(self, source_name: str) -> None:
    """POST to API container to trigger knowledge indexing after enrichment."""
    try:
        resp = requests.post(
            f"{self.knowledge_url}/ingestion/index/{source_name}",  # path changed
            timeout=5,
        )
        resp.raise_for_status()
    except Exception as exc:
        self.logger.warning(
            "Failed to trigger knowledge indexing for source=%s: %s",
            source_name, sanitize_error(exc),
        )
```

### New ingestion router endpoint (`api/ingestion/router.py`):

```python
# api/ingestion/router.py — addition

@router.post("/index/{source_name}", status_code=202)
async def trigger_indexing(
    source_name: str,
    request: Request,
):
    """Internal endpoint: called by EnrichmentService after enrichment completes."""
    indexing_service: KnowledgeIndexingService = request.app.state.indexing_service
    # Fire-and-forget: run indexing in background task
    background_tasks.add_task(indexing_service.index_for_source, source_name)
    return {"status": "accepted", "source": source_name}
```

---

## INF-API-04: PostgreSQL — UNIT-04 Tables

**No new tables** required for UNIT-04. All data needed by the API is read from tables owned by UNIT-01/02/03:

- Query path reads: `ingested_signals`, `ingested_documents`, `enrichment_metadata`, `source_freshness`, `indexing_status`
- Admin reads: `ingestion_runs`, `enrichment_status`, `enrichment_runs`
- Override writes: `signal_classifications` (UNIT-02 table — override updates classification label)

The `query_sessions` placeholder in `shared-infrastructure.md` is **removed** — session history is in-memory only per STR-024 (no DB persistence for PoC).

---

## INF-API-05: `.env.example` Additions

New variables added for UNIT-04:

```dotenv
# UNIT-04: Query API + LLM Integration
LLM_TIMEOUT_SEC=15
ALLOWED_ORIGINS=http://localhost:3000
SYNTHESIS_TOP_K=20
ALERT_WEBHOOK_URL=
QUERY_ERROR_ALERT_THRESHOLD=3
LOG_LEVEL=INFO

# UNIT-02 update: knowledge service URL now points to API container
KNOWLEDGE_SERVICE_URL=http://api:8000
```

---

## INF-API-06: Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-03 | Yes | Compliant | `StructuredLoggingMiddleware` never logs query body or parameters |
| SECURITY-04 | Yes | Compliant | `SecurityHeadersMiddleware` on every response |
| SECURITY-05 | Yes | Compliant | `RequestSizeLimitMiddleware` rejects bodies > 1 MB |
| SECURITY-08 | Yes | Compliant | `ALLOWED_ORIGINS` env var; wildcard not permitted |
| SECURITY-12 | Yes | Compliant | All credentials from env vars; never hardcoded |
| SECURITY-15 | Yes | Compliant | Global error handler returns sanitized error; stack trace to log only |
