# Infrastructure Design — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Infrastructure Summary

| Component | Infrastructure Mapping | Notes |
|---|---|---|
| KnowledgeIndexingService + HybridSearchEngine + CitationEngine + FreshnessTracker | **New standalone container** `product-copilot-knowledge` | FastAPI HTTP service on port 8001 (internal) |
| `knowledge/` module | Runs inside `product-copilot-knowledge` | Also imports `ingestion.logging_config`, `ingestion.alert`, `llm.llm_service` |
| Milvus `signals_index` collection | `product-copilot-milvus` (shared, already running) | Created by `MilvusIndexer.__init__()` if not exists |
| Milvus `documents_index` collection | `product-copilot-milvus` (shared, already running) | Created by `MilvusIndexer.__init__()` if not exists |
| PostgreSQL `indexing_status` table | `product-copilot-postgres` (shared) | Created at startup via `Base.metadata.create_all()` |
| PostgreSQL `source_freshness` table | `product-copilot-postgres` (shared) | Created at startup |
| PostgreSQL `freshness_runs` table | `product-copilot-postgres` (shared) | Created at startup |
| Configuration / Secrets | `.env` file at repo root | New UNIT-03 vars added to `.env.example` |

---

## INF-KNW-01: Standalone Knowledge Container (Q1=B)

UNIT-03 introduces a **new `product-copilot-knowledge` service** in `docker-compose.yml`. It exposes an internal FastAPI HTTP API consumed by:
- `product-copilot-ingestion` — `POST /index/{source_name}` (called by `EnrichmentService` after enrichment)
- `product-copilot-api` (UNIT-04) — `/search`, `/citations`, `/freshness/*`, `/stats` (query path + admin)

**Internal port**: `8001` (not exposed to host; Docker network only)

**Entry point**: `knowledge/main.py` — FastAPI application

**HTTP Endpoints** (internal):

| Method | Path | Called By | Description |
|---|---|---|---|
| `POST` | `/index/{source_name}` | Ingestion + Admin API | Trigger indexing run for source |
| `POST` | `/search` | API (UNIT-04) | Hybrid search — returns ranked results |
| `POST` | `/citations` | API (UNIT-04) | Build citation bundle from record IDs |
| `GET` | `/freshness` | API (UNIT-04) | All source freshness statuses |
| `GET` | `/freshness/{source_name}` | API (UNIT-04) | Single source freshness status |
| `GET` | `/stats` | Admin API (UNIT-04) | Milvus collection stats |

---

## INF-KNW-02: Knowledge Container Dockerfile

**New file**: `docker/Dockerfile.knowledge`

```dockerfile
FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Shared modules
COPY db/         ./db/
COPY ingestion/  ./ingestion/   # provides logging_config, alert
COPY llm/        ./llm/         # provides LLMService (COMP-13)
COPY knowledge/  ./knowledge/   # Knowledge Layer module

CMD ["uvicorn", "knowledge.main:app", "--host", "0.0.0.0", "--port", "8001"]
```

---

## INF-KNW-03: Ingestion Container — EnrichmentService HTTP Call Update

`EnrichmentService` (UNIT-02, runs in `product-copilot-ingestion`) must now call the knowledge service via HTTP instead of a direct Python import.

**`enrichment/enrichment_service.py` update** (replaces direct `KnowledgeIndexingService` instantiation):

```python
import os, requests

KNOWLEDGE_SERVICE_URL = os.environ.get("KNOWLEDGE_SERVICE_URL", "http://knowledge:8001")

class EnrichmentService:
    def __init__(self, engine):
        # ... existing init ...
        self.knowledge_url = KNOWLEDGE_SERVICE_URL

    def _trigger_indexing(self, source_name: str) -> None:
        """POST to knowledge service to index newly enriched signals."""
        try:
            resp = requests.post(
                f"{self.knowledge_url}/index/{source_name}",
                timeout=5,   # fire-and-forget style; indexing runs async in knowledge container
            )
            resp.raise_for_status()
        except Exception as exc:
            self.logger.warning(
                "Failed to trigger knowledge indexing for source=%s: %s",
                source_name, sanitize_error(exc),
            )
            # BR-ENC-003 pattern: log and continue, never block enrichment
```

New env var added to ingestion container: `KNOWLEDGE_SERVICE_URL` (default `http://knowledge:8001`).

---

## INF-KNW-04: PostgreSQL — New UNIT-03 Tables

3 new tables added to the shared `product_copilot` database (created via `Base.metadata.create_all(engine)` at knowledge service startup):

| Table | Owner | Description |
|---|---|---|
| `indexing_status` | UNIT-03 | Per-record Milvus indexing state (PENDING/INDEXED/FAILED) |
| `source_freshness` | UNIT-03 | Per-source summary — last refresh timestamp + staleness flag |
| `freshness_runs` | UNIT-03 | Append-only audit log of all refresh events |

> **Note**: `source_freshness` table ownership moves from UNIT-01 (placeholder in shared-infrastructure.md) to UNIT-03. UNIT-01 continues to call `FreshnessTracker.record_refresh()` — it writes to UNIT-03-owned tables.

---

## INF-KNW-05: Milvus — New Collections

2 new Milvus collections created by `MilvusIndexer.__init__()` at knowledge service startup (if not exist):

| Collection | Schema | Description |
|---|---|---|
| `signals_index` | FloatVector(1536) + metadata fields | Enriched signal embeddings + all enrichment metadata |
| `documents_index` | FloatVector(1536) + chunk fields | Document paragraph chunk embeddings |

> **Note**: These replace the placeholder names (`signal_embeddings`, `document_embeddings`) in `shared-infrastructure.md` — `shared-infrastructure.md` will be updated with the correct names.

---

## INF-KNW-06: Environment Variable Additions

New vars added to `.env.example`:

| Variable | Required | Default | Description |
|---|---|---|---|
| `MILVUS_HOST` | No | `localhost` | Milvus hostname (use `milvus` inside Docker network) |
| `MILVUS_PORT` | No | `19530` | Milvus gRPC port |
| `KNOWLEDGE_SERVICE_URL` | No | `http://knowledge:8001` | Internal URL for knowledge service (used by ingestion container) |

---

## INF-KNW-07: Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-12 | Yes | Compliant | `MILVUS_HOST`, `MILVUS_PORT`, `DATABASE_URL`, `KNOWLEDGE_SERVICE_URL` from env vars only |
| SECURITY-03 | Yes | Compliant | `.env` gitignored; `.env.example` contains no real values |
| SECURITY-08 | Yes | Compliant | Knowledge service port 8001 not exposed to host — Docker internal network only |
