# Deployment Architecture — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Final Stack (after UNIT-05)

```
+------------------------------------------------------------+
|  Browser (port 8000)                                       |
|  React SPA — served as StaticFiles by FastAPI              |
|  Routes: /  (Chat)   /admin  (Admin Dashboard)             |
+-----------------------------+------------------------------+
                              |
              HTTP calls (same origin)
                              |
+-----------------------------v------------------------------+
|  product-copilot-api  (port 8000)                          |
|  FastAPI app  +  knowledge layer (direct imports)          |
|  Serves:                                                   |
|    GET  /              → frontend/dist/index.html          |
|    POST /query/        → QueryOrchestrationService         |
|    GET  /admin/*       → AdminService                      |
|    POST /ingestion/*   → KnowledgeIndexingService          |
|    GET  /health        → liveness probe                    |
+-------+-------------------+----+---------------------------+
        |                   |    |
  SQL queries          Milvus   Ingestion trigger
        |            gRPC       HTTP POST
        v                   |    v
+-------+-------+  +--------v---+--------+
| product-       |  | product-    |        |
| copilot-       |  | copilot-    |        |
| postgres       |  | milvus      |        |
| (port 5432)    |  | (port 19530)|        |
+----------------+  +----+--------+        |
                         |                 |
                    depends on        product-copilot-
                    etcd + minio      ingestion
                                      (port 8002 internal)
```

---

## Container Summary (Final — after UNIT-05)

| Container | Image | Port | Purpose |
|---|---|---|---|
| product-copilot-api | Dockerfile.backend (multi-stage) | 8000 | API + Knowledge Layer + React UI |
| product-copilot-ingestion | ingestion/Dockerfile | 8002 (internal) | Data ingestion scheduler |
| product-copilot-postgres | postgres:15-alpine | 5432 | PostgreSQL metadata store |
| product-copilot-milvus | milvusdb/milvus:v2.4-latest | 19530 | Vector store |
| product-copilot-etcd | quay.io/coreos/etcd:v3.5.5 | 2379 (internal) | Milvus metadata |
| product-copilot-minio | minio/minio | 9000 (internal) | Milvus object storage |

> No separate frontend container. The React build is bundled into `product-copilot-api`.

---

## Build Process for Production

```
docker compose build api
```

This triggers the multi-stage `Dockerfile.backend`:
1. Node.js 18 stage builds `frontend/dist/`
2. Python 3.11 stage installs Python deps + copies backend code + copies `frontend/dist/`
3. Final image runs `uvicorn api.main:app`

FastAPI detects `frontend/dist/` at startup and mounts it as StaticFiles at `/`.

---

## Development vs Production

| Aspect | Development | Production |
|---|---|---|
| Frontend served by | Vite dev server (port 5173) | FastAPI StaticFiles (port 8000) |
| API base URL | `http://localhost:8000` | Same origin (`/`) |
| CORS | Required (`http://localhost:5173` in `ALLOWED_ORIGINS`) | Not needed (same origin) |
| Hot reload | Vite HMR | N/A |
| Frontend build | Not required | `npm run build` via Docker |
