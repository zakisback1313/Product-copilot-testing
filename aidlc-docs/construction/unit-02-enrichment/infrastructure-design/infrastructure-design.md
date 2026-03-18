# Infrastructure Design — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Infrastructure Summary

| Component | Infrastructure Mapping | Notes |
|---|---|---|
| EnrichmentService + LLM components | Bundled into `product-copilot-ingestion` container | No new container (Q1=A); direct Python call from `IngestionOrchestrationService` |
| `LLMService` (`llm/llm_service.py`) | Runs inside `product-copilot-ingestion` container | Shared module; also used by UNIT-04 in a separate container |
| Prompt files (`enrichment/prompts/`) | Baked into container image | Loaded once at startup; restart required to update |
| PostgreSQL enrichment tables | `product-copilot-postgres` (shared) | 8 new tables; same `product_copilot` database |
| Configuration / Secrets | `.env` file at repo root | Enrichment env vars added to `.env.example` |

---

## INF-ENC-01: Enrichment Bundled into Ingestion Container (Q1=A)

`EnrichmentService` is called directly by `IngestionOrchestrationService.run_all()` as a Python method call. Both must share the same Python process. UNIT-02 is therefore **co-deployed** with the ingestion service inside `product-copilot-ingestion`.

**Ingestion `Dockerfile` update** — extend existing Dockerfile to include enrichment and LLM modules:

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# System deps (unchanged from UNIT-01)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2-dev libxslt1-dev libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy all application modules needed by ingestion + enrichment
COPY db/         ./db/
COPY ingestion/  ./ingestion/
COPY enrichment/ ./enrichment/   # UNIT-02 addition
COPY llm/        ./llm/           # UNIT-02 addition (shared LLM service)

CMD ["python", "-m", "ingestion.main"]
```

**`ingestion/main.py` update** — instantiate `EnrichmentService` and pass it to `IngestionOrchestrationService`:

```python
from enrichment.enrichment_service import EnrichmentService

enrichment_service = EnrichmentService(engine=engine)
orchestration_service = IngestionOrchestrationService(
    engine=engine,
    enrichment_service=enrichment_service,
)
```

---

## INF-ENC-02: Prompt Files

Prompt templates are baked into the container image at build time. They live at `enrichment/prompts/` in the repo and are copied by `COPY enrichment/ ./enrichment/` in the Dockerfile.

**Prompt files** (created during Code Generation):
```
enrichment/prompts/
    classify.txt
    map_product.txt
    label_cluster.txt
    extract_personas.txt
    sentiment.txt
```

To update prompts: edit the file, rebuild the container (`docker-compose build ingestion`), restart.

---

## INF-ENC-03: PostgreSQL — New Enrichment Tables

UNIT-02 adds 8 new tables to the shared `product_copilot` database.

| Table | Owner | Description |
|---|---|---|
| `signal_classifications` | UNIT-02 | BUG/ENHANCEMENT/SUPPORT/OTHER per signal |
| `signal_product_mappings` | UNIT-02 | Product area assignment per signal |
| `theme_clusters` | UNIT-02 | Cluster centroids (JSON float arrays) + labels |
| `signal_theme_assignments` | UNIT-02 | Signal → cluster mapping with distance score |
| `signal_persona_extractions` | UNIT-02 | Extracted personas and topics per signal |
| `signal_sentiment` | UNIT-02 | Sentiment label and score per signal |
| `enrichment_status` | UNIT-02 | Overall enrichment status + per-step outcomes |
| `enrichment_runs` | UNIT-02 | Enrichment pipeline run audit trail |

Tables are created at service startup via `Base.metadata.create_all(engine)` — same pattern as UNIT-01. No new PostgreSQL container or configuration needed.

---

## INF-ENC-04: Environment Configuration Additions

New env vars added to `.env.example` (see also updated file at repo root):

| Variable | Required | Default | Notes |
|---|---|---|---|
| `TRUEFOUNDRY_MODEL` | No | `claude-sonnet-4-6` | Completion model; shared with UNIT-04 |
| `TRUEFOUNDRY_EMBEDDING_MODEL` | Yes | — | Embedding model name for theme clustering |
| `PRODUCT_AREAS` | Yes | — | Comma-separated product area list (raises `ConfigurationError` if missing) |
| `THEME_CLUSTER_DISTANCE_THRESHOLD` | No | `0.3` | Cosine distance threshold for cluster assignment |

`TRUEFOUNDRY_BASE_URL` and `TRUEFOUNDRY_API_KEY` already present in `.env.example` from UNIT-01 placeholder.

---

## INF-ENC-05: No Networking Changes

No new container means no new Docker network entries.
`EnrichmentService` communicates with PostgreSQL via the existing `DATABASE_URL` connection pool (inherited from `ingestion/main.py` engine).
`LLMService` communicates with Truefoundry via HTTPS (external — no Docker networking needed).

---

## Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-12 / BR-ENC-024 | Yes | Compliant | `TRUEFOUNDRY_API_KEY`, `PRODUCT_AREAS`, etc. from env vars; no hardcoding |
| SECURITY-03 / BR-ENC-025 | Yes | Compliant | `.env` gitignored; `.env.example` contains no real values |
| SECURITY-15 / BR-ENC-026 | N/A | — | Infrastructure stage; runtime exception handling covered in NFR design (DP-ENC-05) |
