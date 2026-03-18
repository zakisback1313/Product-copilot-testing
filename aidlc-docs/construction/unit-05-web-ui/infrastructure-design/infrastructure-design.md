# Infrastructure Design — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Deployment Decision (Q1=A)

The React frontend is **not deployed as a separate container**. Instead:

1. `docker/Dockerfile.frontend` performs a **multi-stage build**:
   - Stage 1 (`build`): Node.js 18 — runs `npm install` + `npm run build` → outputs `frontend/dist/`
   - Stage 2: Artifacts (`dist/`) are copied into the `product-copilot-api` image

2. `docker/Dockerfile.backend` is **modified** to copy `frontend/dist/` into the image during its own build, and `api/main.py` serves it via FastAPI `StaticFiles` at `/`.

3. `docker-compose.yml` requires **no new service**. The existing `api` service serves both the API and the UI.

---

## INF-UI-01: Frontend Multi-Stage Build — `docker/Dockerfile.frontend`

```dockerfile
# Stage 1: Build React app
FROM node:18-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --production=false
COPY frontend/ ./
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build
# Outputs: /app/frontend/dist/
```

This Dockerfile is standalone and produces only the build artifacts. The backend Dockerfile imports them via multi-stage COPY.

---

## INF-UI-02: Backend Dockerfile Update — `docker/Dockerfile.backend`

The existing `docker/Dockerfile.backend` is modified to include a frontend build stage:

```dockerfile
# --- Frontend build stage ---
FROM node:18-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --production=false
COPY frontend/ ./
ARG VITE_API_BASE_URL=""
RUN npm run build

# --- Backend runtime stage ---
FROM python:3.11-slim AS backend
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Copy built frontend into the backend image
COPY --from=frontend-build /app/frontend/dist ./frontend/dist
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

---

## INF-UI-03: FastAPI Static Files Path Update — `api/main.py`

`api/main.py` already has a static file mount. The path must be updated from `ui/build` to `frontend/dist`:

```python
# Before (placeholder):
_STATIC_DIR = Path(__file__).parent.parent / "ui" / "build"

# After (UNIT-05):
_STATIC_DIR = Path(__file__).parent.parent / "frontend" / "dist"
```

The mount condition `if _STATIC_DIR.exists()` ensures the API still works in dev mode when `frontend/dist/` has not been built.

---

## INF-UI-04: CORS Update for Development

During local development, the Vite dev server runs on port 5173. The `ALLOWED_ORIGINS` env var in `.env` must include `http://localhost:5173`:

```env
ALLOWED_ORIGINS=http://localhost:3000,http://localhost:5173,http://localhost:8000
```

In production (serving from same origin), no CORS is needed for UI → API calls.

---

## INF-UI-05: docker-compose.yml — No New Service

No new service is added. The existing `api` service already exposes port 8000 and uses `docker/Dockerfile.backend`.

The `docker-compose.yml` comment block for the frontend placeholder is removed.

---

## INF-UI-06: Security Compliance

| Security Rule | Status | Implementation |
|---|---|---|
| SECURITY-04 (Security headers) | Compliant | Set by SecurityHeadersMiddleware in UNIT-04 |
| SECURITY-15 (No error details in UI) | Compliant | DP-UI-06 safe error sanitisation |
| SECURITY-03 (No sensitive data in logs) | Compliant | Frontend logs nothing sensitive; no request body logging |
| NFR-UI-SEC01 (No innerHTML) | Compliant | DP-UI-05 React safe rendering |

---

## Development Workflow

```
# Terminal 1: Run API + backend services
docker compose up postgres milvus etcd minio api

# Terminal 2: Run frontend dev server (with HMR)
cd frontend
VITE_API_BASE_URL=http://localhost:8000 npm run dev
# Dev server: http://localhost:5173

# Production build test
cd frontend && npm run build
# Then docker compose up api (serves frontend/dist/)
```
