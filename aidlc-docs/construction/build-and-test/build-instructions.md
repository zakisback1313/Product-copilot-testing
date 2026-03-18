# Build Instructions — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Project Type**: Greenfield — Python backend + React frontend, Docker Compose

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Docker | >= 24 | Docker Desktop or Docker Engine |
| Docker Compose | >= 2.20 | Bundled with Docker Desktop |
| Node.js | >= 18 | Only needed for local frontend dev; Docker handles prod build |
| Python | >= 3.11 | Only needed for running tests locally |
| Git | Any | Clone the repository |

### Required environment variables

Copy `.env.example` to `.env` and fill in all values before building:

```bash
cp .env.example .env
# Edit .env and fill in:
#   TRUEFOUNDRY_API_KEY, TRUEFOUNDRY_BASE_URL
#   JIRA_API_TOKEN, JIRA_BASE_URL, JIRA_USER_EMAIL
#   SF_CLIENT_ID, SF_CLIENT_SECRET, SF_INSTANCE_URL
#   KLAS_TARGET_URL, KLAS_USERNAME, KLAS_PASSWORD
#   CONFLUENCE_API_TOKEN, CONFLUENCE_USER_EMAIL
#   GOOGLE_SERVICE_ACCOUNT_KEY_PATH
#   POSTGRES_PASSWORD (change from 'changeme')
#   PRODUCT_AREAS (comma-separated list)
```

---

## Build Steps

### 1. Clone and enter the workspace

```bash
git clone <repo-url> product-copilot
cd product-copilot
cp .env.example .env
# Fill in .env values
```

### 2. Build the full Docker image stack

The `product-copilot-api` image performs a **multi-stage build**: Node.js 18 builds the React frontend, Python 3.11 packages the backend + frontend/dist together.

```bash
docker compose build
```

Expected output:
- `product-copilot-api` — built from `docker/Dockerfile.backend` (Node.js + Python stages)
- `product-copilot-ingestion` — built from `ingestion/Dockerfile`
- All other services (postgres, milvus, etcd, minio) pull pre-built images

Build typically takes 3–6 minutes on first run (npm ci + pip install).

### 3. Build only the API image (incremental)

```bash
docker compose build api
```

### 4. Build with a custom frontend API URL

```bash
docker compose build --build-arg VITE_API_BASE_URL=https://your-domain.com api
```

### 5. Start all services

```bash
docker compose up -d
```

Services start in dependency order:
1. `etcd` + `minio` (Milvus dependencies)
2. `postgres` + `milvus`
3. `api` (depends on postgres + milvus)
4. `ingestion` (depends on api)

### 6. Verify all containers are healthy

```bash
docker compose ps
```

Expected: all services `running (healthy)` or `running`.

```bash
curl http://localhost:8000/health
# Expected: {"status":"ok"}
```

### 7. Access the application

| URL | Purpose |
|---|---|
| `http://localhost:8000/` | React SPA — Chat interface |
| `http://localhost:8000/admin` | Admin dashboard |
| `http://localhost:8000/docs` | FastAPI Swagger UI |
| `http://localhost:8000/health` | Health check |

---

## Local Development Build (Frontend only)

For frontend hot-reload development without rebuilding the Docker image:

```bash
# Terminal 1: Start backend services
docker compose up postgres milvus etcd minio api

# Terminal 2: Run Vite dev server
cd frontend
npm install
npm run dev
# Dev server: http://localhost:5173
# API calls proxied to http://localhost:8000 via VITE_API_BASE_URL
```

---

## Local Development Build (Backend tests only)

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Build Artifacts

| Artifact | Location | Purpose |
|---|---|---|
| Frontend dist | `frontend/dist/` | Built React SPA (inside Docker image) |
| API image | `product-copilot-api` | Docker image: API + frontend |
| Ingestion image | `product-copilot-ingestion` | Docker image: scheduler |

---

## Troubleshooting

### `npm ci` fails during Docker build
- **Cause**: Corrupted or missing `package-lock.json`
- **Solution**: `cd frontend && npm install && git add package-lock.json`

### `pip install` fails (psycopg2-binary)
- **Cause**: Missing system libs in Python slim image
- **Solution**: Already mitigated — uses `psycopg2-binary` (pre-built wheels)

### Milvus fails to start
- **Cause**: etcd/minio not ready yet
- **Solution**: `docker compose restart milvus` after etcd + minio are healthy

### API container exits immediately
- **Cause**: Missing required env vars or template files
- **Solution**: Check `docker compose logs api`; ensure all `.env` values set and `llm/prompts/*.j2` files exist
