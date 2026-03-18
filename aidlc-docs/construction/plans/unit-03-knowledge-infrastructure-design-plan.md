# Infrastructure Design Plan — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — Infrastructure Design
**Unit Directory**: `knowledge/`

---

## Context

Shared infrastructure (PostgreSQL + Milvus with etcd/minio) is already defined in `shared-infrastructure.md`.

UNIT-03 adds:
- 3 new PostgreSQL tables (`indexing_status`, `source_freshness`, `freshness_runs`)
- 2 new Milvus collections (`signals_index`, `documents_index`)
- New env vars (`MILVUS_HOST`, `MILVUS_PORT`)
- `pymilvus>=2.3.0` to `requirements.txt`

The one open question is container deployment topology since `knowledge/` is consumed by **two** different runtime contexts:
1. `KnowledgeIndexingService` — called by `EnrichmentService` (runs in `product-copilot-ingestion`)
2. `HybridSearchEngine`, `CitationEngine`, `FreshnessTracker` — called by the Query API (will run in `product-copilot-api`, UNIT-04)

---

## Questions

**Q1**: For PoC deployment, how should the `knowledge/` module be distributed across containers?

A) Bundle `knowledge/` into **both** the ingestion container and the future API container — both COPY the module from the monorepo; no new container; no HTTP messaging
B) Create a **standalone `product-copilot-knowledge` container** — exposes an internal HTTP API; both ingestion and API containers call it over the Docker network
C) Bundle `knowledge/` into the **API container only** — `EnrichmentService` calls `KnowledgeIndexingService` via an HTTP POST to the API container after enrichment

[Answer]:B
