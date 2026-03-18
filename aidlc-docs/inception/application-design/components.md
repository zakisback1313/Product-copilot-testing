# Components — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Application Design

---

## Architecture Decisions (from design plan)

| Decision | Choice |
|---|---|
| Connector Structure | Separate Python scripts per source |
| Scheduler | APScheduler (in-process) |
| Vector Store | Milvus (standalone) |
| API Structure | Single FastAPI monolith |
| Frontend | React |

---

## Component Overview

The system is organized into 6 layers, each containing one or more components:

```
+----------------------------------------------------------+
|                    FRONTEND LAYER                        |
|  [React Chat UI]          [React Admin Dashboard]        |
+----------------------------------------------------------+
                              |
+----------------------------------------------------------+
|                  API GATEWAY LAYER                       |
|           [FastAPI Application (monolith)]               |
|    /query/*    /admin/*    /ingestion/trigger/*          |
+----------------------------------------------------------+
          |                    |                |
+------------------+  +------------------+  +-------------+
|  QUERY LAYER     |  |  ADMIN LAYER     |  | INGESTION   |
|  [Query Handler  |  |  [Admin Service] |  | TRIGGER     |
|   per use case]  |  |                  |  | [Scheduler] |
|  [LLM Service]   |  |                  |  |             |
+------------------+  +------------------+  +-------------+
          |                                       |
+----------------------------------------------------------+
|                  KNOWLEDGE LAYER                         |
|  [Milvus Indexer]  [Hybrid Search]  [Citation Engine]   |
|  [Freshness Tracker]                                     |
+----------------------------------------------------------+
          |
+----------------------------------------------------------+
|                 ENRICHMENT LAYER                         |
|  [Classifier]  [Product Mapper]  [Theme Clusterer]       |
|  [Persona Extractor]  [Sentiment Analyzer]               |
+----------------------------------------------------------+
          |
+----------------------------------------------------------+
|                  INGESTION LAYER                         |
|  [JIRA Connector]  [Salesforce Connector]                |
|  [KLAS Connector]  [Confluence Connector]                |
|  [Google Drive Connector]  [APScheduler]                 |
+----------------------------------------------------------+
          |                    |
   +-------------+    +------------------+
   | PostgreSQL  |    |     Milvus       |
   | (metadata,  |    | (vector store)   |
   |  enrichment,|    |                  |
   |  freshness) |    |                  |
   +-------------+    +------------------+
```

---

## Layer 1: Ingestion Layer

### COMP-01: JIRA Connector
**File**: `ingestion/connectors/jira_connector.py`

**Purpose**: Fetches Jira Ideas (IPD) and Jira Service Desk (JSD) tickets via the JIRA REST API v3.

**Responsibilities**:
- Authenticate with JIRA using API token (from secrets manager / env)
- Fetch all Jira Ideas from the configured IPD project
- Fetch all JSD tickets from the configured JSD project
- Perform incremental fetch based on last-updated timestamp
- Normalize raw JIRA data into the standard ingestion schema
- Write normalized records to PostgreSQL staging table
- Update freshness timestamp on success; log error and mark stale on failure

**Interfaces**:
- Input: JIRA base URL, API token, project keys (from env/config)
- Output: Normalized records written to `ingested_signals` table

---

### COMP-02: Salesforce Connector
**File**: `ingestion/connectors/salesforce_connector.py`

**Purpose**: Fetches closed-lost opportunity data and brand-to-solution mappings from Salesforce via OAuth2 REST API.

**Responsibilities**:
- Authenticate using OAuth2 client credentials flow (token refresh on expiry)
- Query closed-lost Opportunity records (SOQL) with relevant fields
- Fetch Account-to-solution mapping data
- Normalize Salesforce records into standard ingestion schema
- Write to `ingested_signals` table
- Update freshness timestamp; handle token expiry gracefully

**Interfaces**:
- Input: Salesforce instance URL, OAuth2 client ID/secret (from env/secrets)
- Output: Normalized deal records in `ingested_signals` table

---

### COMP-03: KLAS Connector
**File**: `ingestion/connectors/klas_connector.py`

**Purpose**: Ingests KLAS customer feedback verbatims via web scraping or structured export.

**Responsibilities**:
- Fetch KLAS feedback using configured method (web scrape or export file)
- Parse and normalize verbatim records into standard ingestion schema
- Write to `ingested_signals` table
- Mark stale on failure; log scraping/parse errors with detail

**Interfaces**:
- Input: KLAS target URL or export path, credentials (from env/config)
- Output: Normalized KLAS verbatims in `ingested_signals` table

---

### COMP-04: Confluence Connector
**File**: `ingestion/connectors/confluence_connector.py`

**Purpose**: Fetches Release Notes and PRD pages from Confluence via the Confluence REST API.

**Responsibilities**:
- Authenticate with Confluence using API token
- Fetch specified pages by page ID or space key (GA Release Notes, PRDs space)
- Convert Confluence page content (Atlassian Document Format) to plain text/markdown
- Normalize into standard document ingestion schema
- Write to `ingested_documents` table
- Track page version; skip re-ingestion if version unchanged

**Interfaces**:
- Input: Confluence base URL, API token, target page/space IDs (from env/config)
- Output: Normalized documents in `ingested_documents` table

---

### COMP-05: Google Drive Connector
**File**: `ingestion/connectors/gdrive_connector.py`

**Purpose**: Fetches documents (Docs, Slides, PDFs) from configured Google Drive folders for Roadmap, User Guides, and PRSM.

**Responsibilities**:
- Authenticate using Google service account key (from env/secrets)
- List files in configured folder IDs; detect added/modified files since last run
- Export Google Docs/Slides to plain text; download PDFs
- Normalize into standard document ingestion schema
- Write to `ingested_documents` table
- Update freshness; log access-denied files as warnings without stopping the run

**Interfaces**:
- Input: Google service account key path, folder IDs (from env/config)
- Output: Normalized documents in `ingested_documents` table

---

### COMP-06: Ingestion Scheduler
**File**: `ingestion/scheduler.py`

**Purpose**: Orchestrates daily execution of all connector scripts using APScheduler and exposes a manual trigger endpoint.

**Responsibilities**:
- Schedule all 5 connectors for daily execution (configurable time)
- Run connectors sequentially; capture and log per-connector status
- After connector runs complete, trigger the Enrichment Pipeline
- Support manual on-demand trigger via internal API call
- Enforce rate limit: max 1 manual trigger per source per 10 minutes
- Write ingestion run status (start time, end time, status, record count) to `ingestion_runs` table

**Interfaces**:
- Triggered by: APScheduler (daily) or API call (manual)
- Calls: COMP-01 through COMP-05, then COMP-07 (EnrichmentService)
- Output: `ingestion_runs` table updated; pipeline execution triggered

---

## Layer 2: Enrichment Layer

### COMP-07: Bug/Enhancement Classifier
**File**: `enrichment/classifier.py`

**Purpose**: Classifies each ingested JSD ticket and KLAS verbatim as Bug, Enhancement, or Configuration/Support using Truefoundary LLM.

**Responsibilities**:
- Read unclassified records from `ingested_signals` table
- Call LLM Service (COMP-13) with classification prompt
- Write classification label and confidence score to `enrichment_metadata` table
- Flag low-confidence records (< 0.7) for human review
- Store human override when applied; prevent overrides from being overwritten on re-run

**Interfaces**:
- Input: Unclassified signals from `ingested_signals`
- Output: Classification label + confidence in `enrichment_metadata`
- Depends on: COMP-13 (LLM Service)

---

### COMP-08: Product Mapper
**File**: `enrichment/product_mapper.py`

**Purpose**: Maps each ingested signal to one or more product areas using LLM inference and a configurable product taxonomy.

**Responsibilities**:
- Read classified signals from `enrichment_metadata`
- Load product taxonomy from configuration file
- Call LLM Service (COMP-13) to infer product area mapping
- Write product area tags and confidence scores to `enrichment_metadata`
- Tag low-confidence mappings (< 0.6) as "Unassigned" and flag for review

**Interfaces**:
- Input: Classified signals; product taxonomy config
- Output: Product area tags in `enrichment_metadata`
- Depends on: COMP-07 (Classifier), COMP-13 (LLM Service)

---

### COMP-09: Theme Clusterer
**File**: `enrichment/theme_clusterer.py`

**Purpose**: Groups semantically similar signals into named theme clusters using vector embeddings.

**Responsibilities**:
- Generate embeddings for all enriched signals via LLM Service (COMP-13)
- Run clustering algorithm on embeddings (e.g., k-means or DBSCAN)
- Generate cluster labels via LLM Service
- Write cluster ID and label to `enrichment_metadata`
- Assign new signals to existing clusters or create new clusters on each run
- Flag clusters with fewer than 3 signals as "Low-signal"

**Interfaces**:
- Input: Enriched signals from `enrichment_metadata`
- Output: Cluster ID and label in `enrichment_metadata`
- Depends on: COMP-08 (Product Mapper), COMP-13 (LLM Service), COMP-14 (Milvus Indexer)

---

### COMP-10: Persona Extractor
**File**: `enrichment/persona_extractor.py`

**Purpose**: Extracts referenced end-user personas and topics from each signal using LLM inference.

**Responsibilities**:
- Read signals from `enrichment_metadata`
- Call LLM Service with persona/topic extraction prompt
- Write extracted persona tags and topic tags to `enrichment_metadata`
- Apply configurable persona taxonomy; tag as "Unknown persona" if none identified

**Interfaces**:
- Input: Signals from `enrichment_metadata`; persona taxonomy config
- Output: Persona + topic tags in `enrichment_metadata`
- Depends on: COMP-08 (Product Mapper), COMP-13 (LLM Service)

---

### COMP-11: Sentiment Analyzer
**File**: `enrichment/sentiment_analyzer.py`

**Purpose**: Assigns a sentiment label and score to each ingested signal.

**Responsibilities**:
- Read signals from `enrichment_metadata`
- Call LLM Service with sentiment analysis prompt
- Write sentiment label (Positive/Neutral/Negative) and score (0–1) to `enrichment_metadata`
- Label ambiguous or very short signals as "Sentiment Undetermined"

**Interfaces**:
- Input: Signals from `enrichment_metadata`
- Output: Sentiment label + score in `enrichment_metadata`
- Depends on: COMP-07 (Classifier), COMP-13 (LLM Service)

---

## Layer 3: Knowledge Layer

### COMP-12: Hybrid Search Engine
**File**: `knowledge/search.py`

**Purpose**: Provides hybrid semantic + keyword search over indexed content in Milvus and PostgreSQL.

**Responsibilities**:
- Accept a natural-language query string and optional filters (product area, date range, source type)
- Generate query embedding via LLM Service (COMP-13)
- Execute semantic (ANN) search in Milvus; execute BM25/keyword search in PostgreSQL full-text index
- Merge and re-rank results using a configurable fusion strategy (e.g., Reciprocal Rank Fusion)
- Return top-K enriched result chunks with source metadata for citation

**Interfaces**:
- Input: Query string, filters
- Output: Ranked list of result chunks with source metadata
- Depends on: COMP-13 (LLM Service for embeddings), COMP-14 (Milvus Indexer)

---

### COMP-13: LLM Service
**File**: `llm/llm_service.py`

**Purpose**: Centralized client for all Truefoundary API (Claude LLM) calls, providing prompt management, response parsing, and error handling.

**Responsibilities**:
- Load base URL and API key from environment variables (`TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY`)
- Provide typed methods for each LLM task: classification, mapping, clustering, extraction, sentiment, query synthesis
- Enforce response constraints (citations only from indexed sources — no hallucination)
- Handle API errors, rate limits, and retries with exponential backoff
- Never log API keys or response content containing sensitive data

**Interfaces**:
- Input: Task type + payload (text, prompt template parameters)
- Output: Structured LLM response (classification label, generated text, embeddings, etc.)
- Depends on: Truefoundary API (external)

---

### COMP-14: Milvus Indexer
**File**: `knowledge/indexer.py`

**Purpose**: Manages indexing of enriched signals and documents into Milvus, and maintains vector store consistency.

**Responsibilities**:
- Connect to Milvus using configured host/port (from env)
- Generate vector embeddings via COMP-13 (LLM Service)
- Insert/update records in Milvus collection with enrichment metadata fields
- Handle re-indexing when source documents are updated
- Delete stale vectors when source records are removed
- Write indexing status and document count to `indexing_status` table

**Interfaces**:
- Input: Enriched records from `enrichment_metadata` + `ingested_documents`
- Output: Vectors stored in Milvus; status in `indexing_status` table
- Depends on: COMP-13 (LLM Service for embeddings), Milvus (external)

---

### COMP-15: Citation Engine
**File**: `knowledge/citation_engine.py`

**Purpose**: Generates validated source citations for every Copilot response.

**Responsibilities**:
- Receive retrieved result chunks (from COMP-12) with source metadata
- Build inline citation markers ([1], [2], …) and map them to source references
- Validate that all cited source IDs exist in the database (prevent ghost citations)
- Mark deleted sources as "[Source no longer available]"
- Format the Sources section appended to each response

**Interfaces**:
- Input: Retrieved result chunks with source metadata
- Output: Inline citation markers + formatted Sources section
- Depends on: COMP-12 (Hybrid Search Engine)

---

### COMP-16: Freshness Tracker
**File**: `knowledge/freshness_tracker.py`

**Purpose**: Tracks and surfaces data freshness state for each source across the system.

**Responsibilities**:
- Record last-successful-refresh timestamp per source after each ingestion run
- Detect sources where last refresh > 24 hours and mark as "stale"
- Expose freshness metadata to the API layer for inclusion in responses
- Provide per-source freshness data to the Admin Dashboard

**Interfaces**:
- Input: Ingestion completion events from COMP-06 (Scheduler)
- Output: Freshness records in `source_freshness` table; queried by API and Admin layers

---

## Layer 4: API Layer

### COMP-17: FastAPI Application
**File**: `api/main.py`

**Purpose**: Single FastAPI monolith exposing all routes — query, admin, and ingestion trigger.

**Responsibilities**:
- Mount query router (`/query/*`), admin router (`/admin/*`), ingestion router (`/ingestion/*`)
- Configure global middleware: HTTP security headers (SECURITY-04), structured logging (SECURITY-03), global error handler (SECURITY-15), request body size limits (SECURITY-05)
- Configure CORS policy restricted to allowed internal origins (SECURITY-08)
- Serve React static build files (production mode)

**Route Groups**:
- `POST /query` — submit a natural-language query
- `GET /admin/sources` — list data source configurations and freshness
- `POST /admin/sources/{source}/refresh` — trigger manual refresh
- `GET /admin/metrics` — pipeline health metrics
- `POST /ingestion/trigger` — internal ingestion trigger (called by scheduler)

**Interfaces**:
- Input: HTTP requests
- Output: JSON responses
- Depends on: COMP-18 (Query Handlers), COMP-19 (Admin Service), COMP-06 (Scheduler)

---

### COMP-18: Query Handlers
**File**: `api/query/handlers.py` (one handler class per use case)

**Purpose**: Routes each natural-language query to the appropriate use case handler, orchestrates retrieval and LLM synthesis, and returns a cited response.

**Sub-components**:
- `RoadmapSynthesisHandler` — handles UC-01 queries
- `RoadmapGapDetectionHandler` — handles UC-02 queries
- `LostDealAnalysisHandler` — handles UC-03 queries
- `ExecutiveInsightHandler` — handles UC-04 queries
- `QueryRouter` — determines which handler to invoke based on query intent

**Responsibilities**:
- Accept validated query input from COMP-17
- Call COMP-12 (Hybrid Search) with appropriate filters per use case
- Call COMP-13 (LLM Service) with retrieved context and use-case-specific prompt
- Call COMP-15 (Citation Engine) to attach citations
- Apply freshness warnings from COMP-16
- Return structured response: narrative + citations + freshness metadata

**Interfaces**:
- Input: Query string + optional filters (product area, date range)
- Output: Structured response JSON
- Depends on: COMP-12, COMP-13, COMP-15, COMP-16

---

### COMP-19: Admin Service
**File**: `api/admin/admin_service.py`

**Purpose**: Handles all admin operations — data source configuration, manual refresh trigger, and monitoring metrics.

**Responsibilities**:
- Return list of configured sources with freshness and ingestion run status
- Validate and persist data source configuration updates
- Trigger manual ingestion refresh via COMP-06 (Scheduler), enforcing rate limit
- Return pipeline health metrics (record counts, enrichment success rate, latency, vector store document count)
- Expose classification override endpoint: update `enrichment_metadata` with human-provided labels

**Interfaces**:
- Input: Admin API requests from COMP-17
- Output: Status data, metrics, trigger confirmation
- Depends on: COMP-06, COMP-16, PostgreSQL (`ingestion_runs`, `enrichment_metadata`, `source_freshness`)

---

## Layer 5: Frontend Layer

### COMP-20: React Chat UI
**File**: `frontend/src/components/Chat/`

**Purpose**: Browser-based natural-language chat interface for Copilot users.

**Responsibilities**:
- Render chat input box and conversation thread
- Submit queries to `POST /query` API endpoint
- Display loading indicator during query processing
- Render Copilot responses with inline citation markers
- Render Sources section with citation details and freshness warnings
- Support session-scoped query history (in-memory; not persisted)

**Interfaces**:
- Calls: `POST /query` API
- Depends on: COMP-21 (Citation Renderer)

---

### COMP-21: Citation Renderer
**File**: `frontend/src/components/Citations/`

**Purpose**: Renders inline citation markers and source reference panels in the chat UI.

**Responsibilities**:
- Parse inline citation markers from response text ([1], [2], …)
- Render citations as clickable superscripts
- On citation click: show tooltip/side panel with source type, ID, title, and excerpt
- Render "Sources" section at response bottom
- Display freshness warning banner when data is stale

**Interfaces**:
- Input: Response object from Query API
- Output: Rendered citation UI

---

### COMP-22: React Admin Dashboard
**File**: `frontend/src/components/Admin/`

**Purpose**: Admin interface for data source management, ingestion status, and pipeline monitoring.

**Responsibilities**:
- Display table of all configured data sources with freshness and run status
- Show error logs link for failed runs
- Provide "Refresh Now" button per source with in-progress state
- Display pipeline health metrics (record counts, enrichment rates, latency, Milvus doc count)
- Show classification override queue with approve/override controls

**Interfaces**:
- Calls: `GET /admin/sources`, `POST /admin/sources/{source}/refresh`, `GET /admin/metrics`

---

## Data Store Components

### COMP-23: PostgreSQL Database
**Purpose**: Relational data store for all structured metadata.

**Tables**:
- `ingested_signals` — raw normalized signals from JIRA JSD, KLAS, Salesforce
- `ingested_documents` — raw normalized documents from Confluence, Google Drive, JIRA IPD
- `enrichment_metadata` — classification, product mapping, cluster, persona, sentiment per signal
- `ingestion_runs` — per-source ingestion run history (status, timestamps, record counts)
- `source_freshness` — last successful refresh timestamp per source
- `indexing_status` — Milvus indexing status per batch
- `customer_identity_map` — Salesforce ↔ JSD customer crosswalk

### COMP-24: Milvus Vector Store
**Purpose**: Vector database for semantic search over all indexed content.

**Collections**:
- `signals_index` — embeddings for signals (JSD, KLAS, Salesforce) with enrichment metadata fields
- `documents_index` — embeddings for document chunks (Confluence, Google Drive, JIRA IPD) with source metadata
