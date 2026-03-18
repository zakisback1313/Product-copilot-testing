# Deployment Architecture — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Full Stack (After UNIT-04)

```
HOST MACHINE (local dev / PoC server)
|
+-- port 3000  --> product-copilot-frontend  (UNIT-05, React dev server)
+-- port 8000  --> product-copilot-api       (UNIT-04, FastAPI — combined API + knowledge)
+-- port 5432  --> product-copilot-postgres  (shared PostgreSQL)
+-- port 19530 --> product-copilot-milvus    (shared Milvus gRPC)
+-- port 9091  --> product-copilot-milvus    (Milvus health check)
|
+-- (internal network only, not host-exposed):
    product-copilot-ingestion  (UNIT-01/02 ingestion + enrichment pipeline)
    product-copilot-etcd       (Milvus dependency)
    product-copilot-minio      (Milvus dependency)
```

## Docker Network — Container-to-Container Communication

```
product-copilot-network (bridge)
|
+-- product-copilot-api         port 8000  (host + network)
|     calls --> postgres:5432
|     calls --> milvus:19530
|     calls --> Truefoundary API (external HTTPS)
|
+-- product-copilot-ingestion   (no host port)
|     calls --> postgres:5432
|     calls --> milvus:19530
|     calls --> api:8000/ingestion/index/{source}  (knowledge indexing trigger)
|     calls --> Truefoundary API (external HTTPS, for enrichment LLM calls)
|
+-- product-copilot-postgres    port 5432  (host + network)
+-- product-copilot-milvus      port 19530, 9091  (host + network)
+-- product-copilot-etcd        (network only)
+-- product-copilot-minio       (network only)
+-- product-copilot-frontend    port 3000  (host + network, UNIT-05)
```

---

## Container Evolution Across Units

| Unit | Container Added | Container Removed | Note |
|---|---|---|---|
| UNIT-01 | `product-copilot-ingestion` | — | Ingestion pipeline |
| UNIT-02 | — | — | Runs inside ingestion container |
| UNIT-03 | `product-copilot-knowledge` (port 8001) | — | Standalone knowledge service |
| **UNIT-04** | **`product-copilot-api` (port 8000)** | **`product-copilot-knowledge`** | Combined API + knowledge; knowledge container replaced |
| UNIT-05 | `product-copilot-frontend` (port 3000) | — | React dev server |

---

## Request Flow — Query Path

```
Browser (port 3000)
    |
    | POST /query  {query, product_area, date_range}
    v
product-copilot-api  (port 8000)
    |
    |-- SecurityHeadersMiddleware
    |-- StructuredLoggingMiddleware
    |-- RequestSizeLimitMiddleware
    |-- CORSMiddleware
    |
    v
QueryOrchestrationService.handle()
    |
    |-- [1] LLMService.classify_intent()      --> Truefoundary API (external)
    |-- [2] HybridSearchEngine.search()       --> Milvus (internal network) + PostgreSQL
    |-- [3] FreshnessTracker.get_all_freshness() --> PostgreSQL
    |-- [4] LLMService.synthesize()           --> Truefoundary API (external)
    |-- [5] CitationEngine.build_citations()  --> PostgreSQL
    |
    v
HTTP 200  QueryResponse (JSON)
    |
    v
Browser renders response with inline citations + freshness warnings
```

---

## Request Flow — Knowledge Indexing Trigger (from Enrichment)

```
product-copilot-ingestion
    |
    | (after enrichment completes for source_name)
    | POST http://api:8000/ingestion/index/{source_name}
    v
product-copilot-api
    |
    v
api/ingestion/router.py  POST /ingestion/index/{source_name}
    |
    | BackgroundTask
    v
KnowledgeIndexingService.index_for_source(source_name)
    |-- MilvusIndexer.index_signals()   --> Milvus
    |-- MilvusIndexer.index_documents() --> Milvus
    |-- IndexingStatus writes           --> PostgreSQL
    |
    v
HTTP 202 Accepted (immediately returned to enrichment service)
```

---

## Request Flow — Admin Path

```
Browser (port 3000)
    |
    | GET /admin/sources
    | GET /admin/metrics
    | POST /admin/sources/{source}/refresh
    | GET /admin/review-queue
    | POST /admin/signals/{id}/override
    v
product-copilot-api  (port 8000)
    |
    v
AdminService
    |-- get_sources_status()     --> PostgreSQL (ingestion_runs, source_freshness)
    |-- get_pipeline_metrics()   --> PostgreSQL + Milvus stats
    |-- trigger_refresh()        --> POST http://ingestion:8002/trigger/{source}
    |-- get_review_queue()       --> PostgreSQL (signal_classifications)
    |-- submit_override()        --> PostgreSQL (signal_classifications UPDATE)
```

---

## Full docker-compose.yml (After UNIT-04)

```yaml
version: "3.9"

services:

  # ── Shared Infrastructure ─────────────────────────────────────────
  postgres:
    image: postgres:15-alpine
    container_name: product-copilot-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - product-copilot-network

  etcd:
    image: quay.io/coreos/etcd:v3.5.5
    container_name: product-copilot-etcd
    restart: unless-stopped
    environment:
      ETCD_AUTO_COMPACTION_MODE: revision
      ETCD_AUTO_COMPACTION_RETENTION: "1000"
      ETCD_QUOTA_BACKEND_BYTES: "4294967296"
      ETCD_SNAPSHOT_COUNT: "50000"
    command: etcd -advertise-client-urls=http://etcd:2379 -listen-client-urls http://0.0.0.0:2379
    volumes:
      - etcd_data:/etcd
    networks:
      - product-copilot-network

  minio:
    image: minio/minio:RELEASE.2023-03-13T19-46-17Z
    container_name: product-copilot-minio
    restart: unless-stopped
    environment:
      MINIO_ACCESS_KEY: minioadmin
      MINIO_SECRET_KEY: minioadmin
    command: minio server /minio_data --console-address ":9001"
    volumes:
      - minio_data:/minio_data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 30s
      timeout: 20s
      retries: 3
    networks:
      - product-copilot-network

  milvus:
    image: milvusdb/milvus:v2.4-latest
    container_name: product-copilot-milvus
    restart: unless-stopped
    command: ["milvus", "run", "standalone"]
    environment:
      ETCD_ENDPOINTS: etcd:2379
      MINIO_ADDRESS: minio:9000
    ports:
      - "19530:19530"
      - "9091:9091"
    volumes:
      - milvus_data:/var/lib/milvus
    depends_on:
      - etcd
      - minio
    networks:
      - product-copilot-network

  # ── UNIT-01 / UNIT-02: Ingestion + Enrichment ──────────────────────
  ingestion:
    build:
      context: .
      dockerfile: docker/Dockerfile.backend
    container_name: product-copilot-ingestion
    restart: unless-stopped
    environment:
      - JIRA_BASE_URL=${JIRA_BASE_URL}
      - JIRA_API_TOKEN=${JIRA_API_TOKEN}
      - JIRA_IPD_PROJECT=${JIRA_IPD_PROJECT}
      - JIRA_JSD_PROJECT=${JIRA_JSD_PROJECT}
      - SF_INSTANCE_URL=${SF_INSTANCE_URL}
      - SF_CLIENT_ID=${SF_CLIENT_ID}
      - SF_CLIENT_SECRET=${SF_CLIENT_SECRET}
      - KLAS_TARGET_URL=${KLAS_TARGET_URL:-}
      - KLAS_EXPORT_PATH=${KLAS_EXPORT_PATH:-}
      - CONFLUENCE_BASE_URL=${CONFLUENCE_BASE_URL}
      - CONFLUENCE_API_TOKEN=${CONFLUENCE_API_TOKEN}
      - GOOGLE_SERVICE_ACCOUNT_KEY_PATH=${GOOGLE_SERVICE_ACCOUNT_KEY_PATH}
      - DB_HOST=postgres
      - DB_PORT=5432
      - DB_NAME=${POSTGRES_DB}
      - DB_USER=${POSTGRES_USER}
      - DB_PASSWORD=${POSTGRES_PASSWORD}
      - TRUEFOUNDRY_BASE_URL=${TRUEFOUNDRY_BASE_URL}
      - TRUEFOUNDRY_API_KEY=${TRUEFOUNDRY_API_KEY}
      - KNOWLEDGE_SERVICE_URL=http://api:8000
      - ALERT_WEBHOOK_URL=${ALERT_WEBHOOK_URL:-}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
    depends_on:
      postgres:
        condition: service_healthy
      api:
        condition: service_started
    networks:
      - product-copilot-network
    command: python -m ingestion.scheduler

  # ── UNIT-04: Query API + Knowledge Layer (combined) ────────────────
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

  # ── UNIT-05: Frontend (added in next unit) ─────────────────────────
  # frontend:  <-- defined in UNIT-05

volumes:
  postgres_data:
  etcd_data:
  minio_data:
  milvus_data:

networks:
  product-copilot-network:
    driver: bridge
```
