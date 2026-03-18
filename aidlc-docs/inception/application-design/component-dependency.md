# Component Dependency — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Application Design

---

## Dependency Matrix

| Component | Depends On | Called By |
|---|---|---|
| COMP-01 JIRA Connector | PostgreSQL | SVC-01 IngestionOrchestration |
| COMP-02 Salesforce Connector | PostgreSQL | SVC-01 IngestionOrchestration |
| COMP-03 KLAS Connector | PostgreSQL | SVC-01 IngestionOrchestration |
| COMP-04 Confluence Connector | PostgreSQL | SVC-01 IngestionOrchestration |
| COMP-05 Google Drive Connector | PostgreSQL | SVC-01 IngestionOrchestration |
| COMP-06 Ingestion Scheduler | SVC-01, COMP-19 Admin | APScheduler (timer), COMP-17 API |
| COMP-07 Classifier | COMP-13 LLM Service, PostgreSQL | SVC-02 EnrichmentService |
| COMP-08 Product Mapper | COMP-13 LLM Service, PostgreSQL | SVC-02 EnrichmentService |
| COMP-09 Theme Clusterer | COMP-13 LLM Service, COMP-14 Milvus | SVC-02 EnrichmentService |
| COMP-10 Persona Extractor | COMP-13 LLM Service, PostgreSQL | SVC-02 EnrichmentService |
| COMP-11 Sentiment Analyzer | COMP-13 LLM Service, PostgreSQL | SVC-02 EnrichmentService |
| COMP-12 Hybrid Search | COMP-13 LLM Service, COMP-14 Milvus, PostgreSQL | SVC-04 QueryOrchestration |
| COMP-13 LLM Service | Truefoundary API (external) | COMP-07–12, COMP-14, SVC-02–04 |
| COMP-14 Milvus Indexer | COMP-13 LLM Service, Milvus (external) | SVC-03 KnowledgeIndexing, COMP-12 |
| COMP-15 Citation Engine | PostgreSQL | SVC-04 QueryOrchestration |
| COMP-16 Freshness Tracker | PostgreSQL | SVC-01, SVC-04, COMP-19 Admin |
| COMP-17 FastAPI App | COMP-18, COMP-19, COMP-06 | HTTP clients (browser, React) |
| COMP-18 Query Handlers | SVC-04 QueryOrchestration | COMP-17 FastAPI App |
| COMP-19 Admin Service | SVC-01, COMP-14, COMP-16, PostgreSQL | COMP-17 FastAPI App |
| COMP-20 React Chat UI | COMP-17 (POST /query) | User (browser) |
| COMP-21 Citation Renderer | COMP-20 React Chat UI | COMP-20 |
| COMP-22 React Admin Dashboard | COMP-17 (GET/POST /admin/*) | Data Admin (browser) |
| COMP-23 PostgreSQL | — (external infrastructure) | All components that persist data |
| COMP-24 Milvus | — (external infrastructure) | COMP-14, COMP-12 |

---

## Data Flow Diagram

### Ingestion Data Flow

```
[External Sources]
       |
  JIRA API -----> COMP-01 JIRA Connector -------+
  Salesforce ---> COMP-02 Salesforce Connector --+
  KLAS ---------> COMP-03 KLAS Connector ---------+---> PostgreSQL
  Confluence ---> COMP-04 Confluence Connector ---+    (ingested_signals
  Google Drive -> COMP-05 Google Drive Connector -+     ingested_documents)
                                                  |
                              SVC-01 IngestionOrchestrationService
                                                  |
                                                  v
                              SVC-02 EnrichmentService
                              COMP-07 Classify
                              COMP-08 Map Product
                              COMP-09 Cluster Themes
                              COMP-10 Extract Personas
                              COMP-11 Analyze Sentiment
                                                  |
                                                  v
                                           PostgreSQL
                                        (enrichment_metadata)
                                                  |
                              SVC-03 KnowledgeIndexingService
                                                  |
                                   COMP-14 Milvus Indexer
                                   COMP-13 LLM Service (embeddings)
                                                  |
                                                  v
                                           COMP-24 Milvus
                                      (signals_index,
                                       documents_index)
```

### Query Data Flow

```
[User Browser]
      |
  COMP-20 React Chat UI
      |
  POST /query
      |
  COMP-17 FastAPI App
      |
  SVC-04 QueryOrchestrationService
      |
  COMP-18 QueryRouter ---> identify use case
      |
  COMP-12 Hybrid Search Engine
      |--- semantic: COMP-14 Milvus (ANN search)
      |--- keyword:  PostgreSQL (BM25 full-text)
      |
  COMP-13 LLM Service (Truefoundary API)
      |  [synthesize with retrieved context]
      |
  COMP-15 Citation Engine ---> validate + format citations
      |
  COMP-16 Freshness Tracker ---> attach freshness warnings
      |
  QueryResponse (narrative + citations + freshness)
      |
  COMP-17 FastAPI App
      |
  COMP-20 React Chat UI ---> COMP-21 Citation Renderer
      |
  [User sees response]
```

### Admin Data Flow

```
[Data Admin Browser]
      |
  COMP-22 React Admin Dashboard
      |
  GET /admin/sources      --> COMP-19 AdminService --> COMP-16 FreshnessTracker + PostgreSQL
  POST /admin/sources/*/refresh --> COMP-19 --> SVC-01 (manual refresh trigger)
  GET /admin/metrics      --> COMP-19 --> PostgreSQL + COMP-14.get_collection_stats()
  POST /admin/override    --> COMP-19 --> COMP-07.apply_override() --> PostgreSQL
```

---

## Communication Patterns

| Pattern | Components | Description |
|---|---|---|
| Direct method call | All intra-process | Python function calls within the same process |
| HTTP REST | COMP-17 ↔ COMP-20/22 | FastAPI JSON API consumed by React frontend |
| External HTTP | COMP-13 → Truefoundary | REST API call to LLM service |
| External HTTP | COMP-01 → JIRA API | JIRA REST API v3 |
| External HTTP | COMP-02 → Salesforce | Salesforce REST API (OAuth2) |
| External HTTP | COMP-03 → KLAS | Web scrape or export HTTP |
| External HTTP | COMP-04 → Confluence | Confluence REST API |
| External HTTP | COMP-05 → Google Drive | Google Drive API v3 |
| gRPC / SDK | COMP-14 ↔ Milvus | Milvus Python SDK (pymilvus) |
| SQL | All DB components → PostgreSQL | SQLAlchemy ORM |

---

## Critical Dependency Paths

### Path 1: Ingestion → Enrichment → Index (blocking for query availability)
```
COMP-01–05 → SVC-01 → SVC-02 (COMP-07→08→09→10→11) → SVC-03 (COMP-14) → Milvus
```
New data is not queryable until this full path completes.

### Path 2: Query Response (real-time, must complete in ≤ 30s)
```
COMP-17 → SVC-04 → COMP-12 → COMP-13 (LLM) → COMP-15 → COMP-16 → COMP-17
```
LLM synthesis is the dominant latency factor. Retrieval (COMP-12) must return results before LLM call.

### Path 3: LLM Service (COMP-13) is a single point of dependency
```
Used by: COMP-07, COMP-08, COMP-09, COMP-10, COMP-11, COMP-12, COMP-14
```
If Truefoundary API is unavailable: enrichment queues pending records; queries return error. Must implement retry + graceful degradation in COMP-13.

---

## Deployment Topology (Local PoC)

```
+------------------------------------------+
|          Docker Compose / K8s            |
|                                          |
|  +------------------+  +--------------+ |
|  |  FastAPI App     |  |  APScheduler | |
|  |  (COMP-17)       |  |  (COMP-06)   | |
|  |  + Query API     |  |              | |
|  |  + Admin API     |  +--------------+ |
|  |  + React build   |        |          |
|  +------------------+        |          |
|           |                  |          |
|  +------------------+        |          |
|  |   PostgreSQL     |<-------+----------+
|  |   (COMP-23)      |                   |
|  +------------------+                   |
|                                         |
|  +------------------+                   |
|  |     Milvus       |                   |
|  |   (COMP-24)      |                   |
|  +------------------+                   |
+------------------------------------------+
         |                  |
  [Truefoundary API]   [External Data Sources]
  (COMP-13 — external)  (JIRA, Salesforce,
                         KLAS, Confluence,
                         Google Drive)
```
