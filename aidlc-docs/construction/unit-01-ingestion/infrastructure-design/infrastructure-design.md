# Infrastructure Design — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Infrastructure Summary

| Component | Infrastructure Mapping | Notes |
|---|---|---|
| Ingestion Service (APScheduler + connectors) | Docker container `product-copilot-ingestion` | Dedicated; own Dockerfile at `ingestion/Dockerfile` |
| PostgreSQL | Docker container `postgres:15-alpine` | Shared with API and other units |
| Milvus | Docker container `milvusdb/milvus:v2.4-latest` | Shared with API and other units |
| Configuration / Secrets | `.env` file at repo root | gitignored; `.env.example` checked in |
| Orchestration | `docker-compose.yml` at repo root | PoC local development; K8s manifests deferred |

---

## INF-01: Ingestion Service Container

**Image name**: `product-copilot-ingestion`
**Build context**: `ingestion/`
**Dockerfile**: `ingestion/Dockerfile`

**Container responsibilities**:
- Start APScheduler `BackgroundScheduler` on container startup
- Run daily ingestion at configured `INGESTION_SCHEDULE_HOUR` (default 2 AM UTC)
- Expose no HTTP ports (no API in this container)
- Accept manual trigger via FastAPI admin endpoint (UNIT-04 will call ingestion via internal service call or shared DB queue — deferred to UNIT-04 design)

**Dockerfile design**:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system deps for lxml, pdfminer, psycopg2
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2-dev libxslt1-dev libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy ingestion module only (not entire monorepo)
COPY ingestion/ ./ingestion/

# Entry point: starts APScheduler and blocks
CMD ["python", "-m", "ingestion.main"]
```

**Restart policy**: `restart: unless-stopped` in docker-compose — ensures ingestion resumes after crash without manual intervention.

**Resource guidance** (PoC — not enforced in docker-compose):
- Memory: ~256 MB typical; spike to ~512 MB during large Google Drive PDF extraction
- CPU: Low baseline; spikes during connector fetch and upsert batches

---

## INF-02: PostgreSQL Container

**Image**: `postgres:15-alpine`
**Container name**: `product-copilot-postgres`
**Port mapping**: `5432:5432` (host:container) — accessible from host for dev tools (DBeaver, psql)

**Database**: `product_copilot` (single database for PoC — all units share)

**Volumes**:
- `postgres_data:/var/lib/postgresql/data` — named Docker volume for persistence across container restarts

**Initialization**:
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` set from `.env`
- No init scripts at this stage — database schema created by SQLAlchemy `Base.metadata.create_all()` at application startup

**Health check** (used by dependent services):
```yaml
healthcheck:
  test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
  interval: 10s
  timeout: 5s
  retries: 5
```

---

## INF-03: Milvus Container

**Image**: `milvusdb/milvus:v2.4-latest`
**Container name**: `product-copilot-milvus`
**Ports**: `19530:19530` (gRPC), `9091:9091` (HTTP health)

**Note**: Milvus is shared with the API and all other units. It is defined in shared infrastructure (see `shared-infrastructure.md`) and included in `docker-compose.yml` as a shared service. UNIT-01 does not interact with Milvus directly; it is listed here for completeness as a shared platform dependency.

**Volumes**:
- `milvus_data:/var/lib/milvus` — named volume for vector index persistence

**Dependencies**: Milvus requires `etcd` and `minio` standalone containers (Milvus standalone mode includes these in a single compose profile).

---

## INF-04: Environment Configuration

**Approach**: Single `.env` file at repo root.

**`.env.example`** (checked into git — no real values):
```
# PostgreSQL
POSTGRES_DB=product_copilot
POSTGRES_USER=copilot
POSTGRES_PASSWORD=changeme
DATABASE_URL=postgresql://copilot:changeme@postgres:5432/product_copilot

# Connector HTTP Timeouts
CONNECTOR_CONNECT_TIMEOUT=10
CONNECTOR_READ_TIMEOUT=30

# Logging
LOG_LEVEL=INFO

# Ingestion Schedule
INGESTION_SCHEDULE_HOUR=2
INGESTION_SLOW_RUN_WARN_SECONDS=3600
CONNECTOR_SLOW_RUN_WARN_SECONDS=600

# Alerting (optional)
ALERT_WEBHOOK_URL=

# JIRA
JIRA_BASE_URL=https://your-org.atlassian.net
JIRA_API_TOKEN=your_jira_api_token
JIRA_USER_EMAIL=you@innovaccer.com
JIRA_JSD_PROJECT=JSD
JIRA_IPD_PROJECT=IPD

# Salesforce
SF_INSTANCE_URL=https://your-org.my.salesforce.com
SF_CLIENT_ID=your_sf_client_id
SF_CLIENT_SECRET=your_sf_client_secret

# KLAS
KLAS_TARGET_URL=https://klas.internal/feedback
KLAS_USERNAME=your_klas_username
KLAS_PASSWORD=your_klas_password

# Confluence
CONFLUENCE_BASE_URL=https://your-org.atlassian.net
CONFLUENCE_API_TOKEN=your_confluence_api_token
CONFLUENCE_USER_EMAIL=you@innovaccer.com
CONFLUENCE_PAGE_IDS=12345,67890

# Google Drive
GOOGLE_SERVICE_ACCOUNT_KEY_PATH=/secrets/google-service-account.json
GOOGLE_DRIVE_FOLDER_IDS=folder_id_1,folder_id_2

# Truefoundary (LLM — used by UNIT-04, defined here for completeness)
TRUEFOUNDRY_BASE_URL=https://llm-gateway.truefoundry.com
TRUEFOUNDRY_API_KEY=your_truefoundry_api_key
```

**`.env` file security**:
- `.gitignore` entry: `.env` (never committed)
- `.env.example` is the safe template committed to the repo
- Google service account key: mounted as a Docker secret volume (see INF-05)

---

## INF-05: Google Service Account Key Mounting

The Google service account JSON key file cannot be passed as an env var (it is a file, not a string). It is handled via a Docker bind mount.

**Approach**:
- Developer places the key file at `secrets/google-service-account.json` (local machine, gitignored)
- docker-compose mounts it read-only into the ingestion container at `/secrets/google-service-account.json`
- `GOOGLE_SERVICE_ACCOUNT_KEY_PATH=/secrets/google-service-account.json` in `.env`

**gitignore entry**: `secrets/` — the entire secrets directory is never committed.

---

## INF-06: Inter-Service Networking

All containers share a single Docker bridge network `product-copilot-network`.

**DNS names** (Docker internal):
| Service | Internal DNS | Port |
|---|---|---|
| ingestion | `ingestion` | — (no port exposed) |
| api | `api` | `8000` |
| postgres | `postgres` | `5432` |
| milvus | `milvus` | `19530` |
| frontend | `frontend` | `3000` |

**`DATABASE_URL`** in `.env` uses the internal DNS: `postgresql://copilot:changeme@postgres:5432/product_copilot`

---

## Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-12 | Yes | Compliant | All credentials via `.env` (env vars); Google key via bind-mounted file at configurable path |
| SECURITY-03 | Yes | Compliant | `.env` gitignored; `.env.example` contains no real values |
| SECURITY-15 | N/A | — | Infrastructure design stage; runtime error handling in NFR design |
