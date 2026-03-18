# Application Design — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Application Design
**Consolidated View** — see individual files for full detail.

---

## Architecture Summary

| Decision | Choice | Rationale |
|---|---|---|
| Connector Structure | Separate Python scripts per source | Simpler, independently runnable, easy to debug per source |
| Scheduler | APScheduler (in-process) | No extra infrastructure for PoC; sufficient for <20 users |
| Vector Store | Milvus (standalone) | Better scalability than pgvector; open-source |
| API Structure | Single FastAPI monolith | Simpler for PoC; all routes in one app |
| Frontend | React | Rich ecosystem; ideal for chat UI |
| LLM Backend | Truefoundary API (Claude LLM) | Configurable via `TRUEFOUNDRY_BASE_URL` + `TRUEFOUNDRY_API_KEY` env vars |
| Relational DB | PostgreSQL | Metadata, enrichment, freshness, ingestion runs |

---

## System Layers (6 layers, 24 components)

| Layer | Components | Purpose |
|---|---|---|
| **Ingestion** | COMP-01–06 | Source connectors + APScheduler |
| **Enrichment** | COMP-07–11 | Classify, map, cluster, extract, sentiment |
| **Knowledge** | COMP-12–16 | Search, LLM, Milvus, citations, freshness |
| **API** | COMP-17–19 | FastAPI monolith, query handlers, admin |
| **Frontend** | COMP-20–22 | React chat UI, citation renderer, admin dashboard |
| **Data Stores** | COMP-23–24 | PostgreSQL + Milvus |

---

## Services (5 orchestration services)

| Service | Purpose |
|---|---|
| **SVC-01** IngestionOrchestrationService | Runs all connectors → enrichment → indexing |
| **SVC-02** EnrichmentService | Pipelines enrichment steps in sequence |
| **SVC-03** KnowledgeIndexingService | Indexes enriched records into Milvus |
| **SVC-04** QueryOrchestrationService | Routes query → retrieval → LLM → citations |
| **SVC-05** AdminService | Admin operations + manual refresh orchestration |

---

## Key Data Flows

### Daily Ingestion Pipeline
```
APScheduler (daily)
  -> SVC-01 IngestionOrchestration
    -> COMP-01..05 (connectors) -> PostgreSQL (raw data)
    -> SVC-02 Enrichment (classify → map → cluster → persona → sentiment) -> PostgreSQL (enrichment_metadata)
    -> SVC-03 KnowledgeIndexing -> COMP-14 Milvus Indexer -> Milvus (vectors)
    -> COMP-16 FreshnessTracker (update timestamps)
```

### Query Response (≤ 30s SLA)
```
User (React) -> POST /query
  -> COMP-17 FastAPI
    -> SVC-04 QueryOrchestration
      -> COMP-18 QueryRouter (identify use case)
      -> COMP-12 Hybrid Search (Milvus ANN + PostgreSQL BM25)
      -> COMP-13 LLM Service (Truefoundary API — synthesize)
      -> COMP-15 Citation Engine (validate + format)
      -> COMP-16 Freshness Tracker (attach warnings)
  -> QueryResponse (narrative + citations + freshness)
-> User sees cited response
```

---

## PostgreSQL Schema (summary)

| Table | Purpose |
|---|---|
| `ingested_signals` | Raw normalized signals (JSD, KLAS, Salesforce) |
| `ingested_documents` | Raw normalized documents (Confluence, Google Drive, JIRA IPD) |
| `enrichment_metadata` | Classification, product area, cluster, persona, sentiment per signal |
| `ingestion_runs` | Per-source run history (status, timestamps, record count) |
| `source_freshness` | Last successful refresh per source |
| `indexing_status` | Milvus indexing batch status |
| `customer_identity_map` | Salesforce ↔ JSD customer crosswalk |

---

## Milvus Collections (summary)

| Collection | Contents |
|---|---|
| `signals_index` | Vector embeddings for signals (JSD, KLAS, Salesforce) + enrichment metadata fields |
| `documents_index` | Vector embeddings for document chunks (Confluence, Google Drive, JIRA IPD) + source metadata |

---

## Critical Risk: LLM Service Dependency

COMP-13 (LLM Service) is used by 9 components. If Truefoundary API is unavailable:
- **Enrichment**: Records queued as "pending enrichment" — not queryable until enriched
- **Queries**: Return graceful error "Unable to process your query at this time"
- **Mitigation**: Exponential backoff + retry in COMP-13; graceful degradation in all callers

---

## Security Compliance (Application Design stage)

| Rule | Status | Note |
|---|---|---|
| SECURITY-01 | N/A | Storage encryption — addressed in Infrastructure Design |
| SECURITY-02 | N/A | Network logging — addressed in Infrastructure Design |
| SECURITY-03 | Compliant | Structured logging middleware in COMP-17; no secrets/PII in logs |
| SECURITY-04 | Compliant | SecurityHeadersMiddleware in COMP-17 |
| SECURITY-05 | Compliant | Input validation + RequestSizeLimitMiddleware in COMP-17; parameterized queries via SQLAlchemy |
| SECURITY-06 | N/A | IAM policies — addressed in Infrastructure Design |
| SECURITY-07 | N/A | Network config — addressed in Infrastructure Design |
| SECURITY-08 | Compliant (exception) | No auth for PoC — documented exception; CORS restricted to internal origins in COMP-17 |
| SECURITY-09 | Compliant | Generic error messages via global error handler (COMP-17); no stack traces to users |
| SECURITY-10 | N/A | Dependency pinning — addressed in Code Generation |
| SECURITY-11 | Compliant | Security logic isolated (LLMService, CitationEngine, Auth middleware in COMP-17); rate limiting on POST /query and admin refresh |
| SECURITY-12 | N/A | No password auth in PoC; no hardcoded credentials — all secrets via env vars |
| SECURITY-13 | Compliant | No unsafe deserialization; all external data parsed via schema validators |
| SECURITY-14 | N/A | Log retention + alerting — addressed in Infrastructure Design |
| SECURITY-15 | Compliant | Global error handler in COMP-17; all external calls wrapped in try/except in all components |

---

## Artifact Reference

| Artifact | File |
|---|---|
| Full component definitions | `application-design/components.md` |
| Method signatures | `application-design/component-methods.md` |
| Service orchestration | `application-design/services.md` |
| Dependency matrix + data flows | `application-design/component-dependency.md` |
| This consolidated view | `application-design/application-design.md` |
