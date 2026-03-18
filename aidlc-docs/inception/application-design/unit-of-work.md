# Units of Work — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Units Generation

---

## Code Organization Strategy

**Repository structure**: Single monorepo, layered top-level directories per layer.
**Dependency management**: Single shared `requirements.txt` for all backend units.
**Frontend**: Co-located in `frontend/` directory within the same repo.

### Directory Structure

```
product-copilot/                   <- workspace root (application code)
|
+-- ingestion/                     <- Unit 1: Data Ingestion Service
|   +-- connectors/
|   |   +-- jira_connector.py
|   |   +-- salesforce_connector.py
|   |   +-- klas_connector.py
|   |   +-- confluence_connector.py
|   |   +-- gdrive_connector.py
|   |   +-- base_connector.py      <- shared interface
|   +-- scheduler.py               <- APScheduler setup
|   +-- orchestration_service.py   <- SVC-01
|   +-- models.py                  <- ingestion-layer DB models
|
+-- enrichment/                    <- Unit 2: Enrichment Pipeline
|   +-- classifier.py              <- COMP-07
|   +-- product_mapper.py          <- COMP-08
|   +-- theme_clusterer.py         <- COMP-09
|   +-- persona_extractor.py       <- COMP-10
|   +-- sentiment_analyzer.py      <- COMP-11
|   +-- enrichment_service.py      <- SVC-02
|   +-- models.py                  <- enrichment metadata DB models
|
+-- knowledge/                     <- Unit 3: Knowledge Layer
|   +-- search.py                  <- COMP-12 hybrid search
|   +-- indexer.py                 <- COMP-14 Milvus indexer
|   +-- citation_engine.py         <- COMP-15
|   +-- freshness_tracker.py       <- COMP-16
|   +-- indexing_service.py        <- SVC-03
|   +-- models.py                  <- freshness + indexing DB models
|
+-- llm/                           <- shared LLM client (used by Units 1-4)
|   +-- llm_service.py             <- COMP-13 Truefoundary API client
|   +-- prompts/                   <- prompt templates per use case
|       +-- classify.txt
|       +-- map_product.txt
|       +-- synthesize_roadmap.txt
|       +-- synthesize_gap.txt
|       +-- synthesize_lost_deal.txt
|       +-- synthesize_executive.txt
|
+-- api/                           <- Unit 4: Query API + LLM Integration
|   +-- main.py                    <- COMP-17 FastAPI app entry point
|   +-- middleware/
|   |   +-- security_headers.py    <- SECURITY-04
|   |   +-- logging_middleware.py  <- SECURITY-03
|   |   +-- request_size.py        <- SECURITY-05
|   +-- query/
|   |   +-- router.py              <- /query/* routes
|   |   +-- handlers.py            <- COMP-18 use case handlers
|   |   +-- query_service.py       <- SVC-04
|   |   +-- schemas.py             <- Pydantic request/response models
|   +-- admin/
|   |   +-- router.py              <- /admin/* routes
|   |   +-- admin_service.py       <- COMP-19 / SVC-05
|   |   +-- schemas.py
|   +-- ingestion/
|       +-- router.py              <- /ingestion/* routes (trigger)
|
+-- frontend/                      <- Unit 5: Web UI + Admin Dashboard
|   +-- src/
|   |   +-- components/
|   |   |   +-- Chat/
|   |   |   |   +-- ChatWindow.jsx
|   |   |   |   +-- ChatInput.jsx
|   |   |   |   +-- MessageBubble.jsx
|   |   +-- Citations/
|   |   |   +-- CitationMarker.jsx
|   |   |   +-- CitationPanel.jsx
|   |   |   +-- SourcesList.jsx
|   |   +-- Admin/
|   |       +-- SourcesTable.jsx
|   |       +-- MetricsDashboard.jsx
|   |       +-- RefreshButton.jsx
|   |       +-- OverrideQueue.jsx
|   +-- App.jsx
|   +-- package.json
|   +-- package-lock.json
|
+-- db/
|   +-- base.py                    <- SQLAlchemy base + engine setup
|   +-- migrations/                <- Alembic migrations
|
+-- tests/
|   +-- unit/
|   +-- integration/
|
+-- docker/
|   +-- Dockerfile.backend
|   +-- Dockerfile.frontend
|
+-- docker-compose.yml
+-- requirements.txt               <- single shared backend requirements
+-- .env.example                   <- env variable template (no secrets)
+-- README.md
```

---

## Unit Definitions

---

### UNIT-01: Data Ingestion Service

**Directory**: `ingestion/`
**Implementation Order**: 1st (no dependencies — foundational layer)

**Purpose**: Fetches raw data from all 9 configured sources on a daily schedule and on manual trigger, normalizing records into a standard schema for downstream enrichment.

**Components**:
- COMP-01: JIRA Connector
- COMP-02: Salesforce Connector
- COMP-03: KLAS Connector
- COMP-04: Confluence Connector
- COMP-05: Google Drive Connector
- COMP-06: Ingestion Scheduler (APScheduler)
- SVC-01: IngestionOrchestrationService

**Data Produced**:
- `ingested_signals` table — normalized signals from JIRA JSD, KLAS, Salesforce
- `ingested_documents` table — normalized documents from Confluence, Google Drive, JIRA IPD
- `ingestion_runs` table — run history per source

**External Dependencies**:
- JIRA REST API v3 (credentials: `JIRA_BASE_URL`, `JIRA_API_TOKEN`)
- Salesforce REST API OAuth2 (credentials: `SF_INSTANCE_URL`, `SF_CLIENT_ID`, `SF_CLIENT_SECRET`)
- KLAS web scrape / export (credentials: `KLAS_TARGET_URL` or `KLAS_EXPORT_PATH`)
- Confluence REST API (credentials: `CONFLUENCE_BASE_URL`, `CONFLUENCE_API_TOKEN`)
- Google Drive API v3 (credentials: `GOOGLE_SERVICE_ACCOUNT_KEY_PATH`)

**Stories**: STR-001, STR-002, STR-003, STR-004, STR-005, STR-026, STR-027

---

### UNIT-02: Enrichment Pipeline

**Directory**: `enrichment/`
**Implementation Order**: 2nd (depends on Unit 1 data in PostgreSQL)

**Purpose**: Processes all raw ingested signals through a 5-step enrichment pipeline — classification, product mapping, theme clustering, persona extraction, and sentiment analysis — producing structured metadata for the knowledge layer.

**Components**:
- COMP-07: Bug/Enhancement Classifier
- COMP-08: Product Mapper
- COMP-09: Theme Clusterer
- COMP-10: Persona Extractor
- COMP-11: Sentiment Analyzer
- SVC-02: EnrichmentService

**Data Produced**:
- `enrichment_metadata` table — all enrichment fields per signal

**Internal Dependencies**:
- Unit 1: reads from `ingested_signals`
- `llm/llm_service.py`: all enrichment steps call LLM Service (COMP-13)

**Stories**: STR-006, STR-007, STR-008, STR-009, STR-010, STR-015

---

### UNIT-03: Knowledge Layer

**Directory**: `knowledge/`
**Implementation Order**: 3rd (depends on enriched data from Unit 2)

**Purpose**: Indexes all enriched content into Milvus for semantic search, provides hybrid retrieval, generates validated citations, and tracks data freshness.

**Components**:
- COMP-12: Hybrid Search Engine
- COMP-14: Milvus Indexer
- COMP-15: Citation Engine
- COMP-16: Freshness Tracker
- SVC-03: KnowledgeIndexingService

**Data Produced**:
- Milvus `signals_index` collection — vector embeddings for signals
- Milvus `documents_index` collection — vector embeddings for document chunks
- `indexing_status` table
- `source_freshness` table

**Internal Dependencies**:
- Unit 2: reads from `enrichment_metadata`
- `llm/llm_service.py`: used for embedding generation (COMP-14) and query embedding (COMP-12)
- Milvus: external vector store (`MILVUS_HOST`, `MILVUS_PORT`)

**Stories**: STR-011, STR-012, STR-013

---

### UNIT-04: Query API + LLM Integration

**Directory**: `api/`
**Implementation Order**: 4th (depends on Units 1–3 for queryable data)

**Purpose**: Exposes the FastAPI application with all routes. Orchestrates the end-to-end query lifecycle for all 4 use cases. Handles admin operations and manual ingestion triggers.

**Components**:
- COMP-17: FastAPI Application
- COMP-18: Query Handlers (4 use case handlers + QueryRouter)
- COMP-19: Admin Service
- SVC-04: QueryOrchestrationService

**Shared**:
- `llm/llm_service.py` (COMP-13): used for synthesis calls

**Internal Dependencies**:
- Unit 3: calls COMP-12 (search), COMP-15 (citations), COMP-16 (freshness)
- Unit 1: calls COMP-06 (manual refresh trigger via admin)

**Stories**: STR-014, STR-016, STR-017, STR-018, STR-019, STR-020, STR-021

---

### UNIT-05: Web UI + Admin Dashboard

**Directory**: `frontend/`
**Implementation Order**: 5th (depends on Unit 4 API being available)

**Purpose**: React-based web application providing the chat interface for Copilot users and the admin dashboard for data source management and monitoring.

**Components**:
- COMP-20: React Chat UI
- COMP-21: Citation Renderer
- COMP-22: React Admin Dashboard

**Internal Dependencies**:
- Unit 4: consumes `POST /query`, `GET /admin/sources`, `POST /admin/sources/*/refresh`, `GET /admin/metrics`

**Stories**: STR-022, STR-023, STR-024, STR-025, STR-028
