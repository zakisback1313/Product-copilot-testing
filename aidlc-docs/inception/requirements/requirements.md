# Requirements Document — Innovaccer Product Copilot

**Generated**: 2026-03-17
**Phase**: INCEPTION — Requirements Analysis
**Depth Level**: Comprehensive

---

## Intent Analysis Summary

| Field | Value |
|---|---|
| **User Request** | Build an internal AI Copilot for product leaders to synthesize roadmap signals, detect gaps, analyze lost deals, and generate executive insights from unified data sources |
| **Request Type** | New Project (Greenfield) |
| **Scope Estimate** | System-wide — multi-component, multi-data-source integration |
| **Complexity Estimate** | Complex — RAG pipeline, multiple integrations, enrichment layer, web UI |
| **Source Document** | PR/FAQ — Innovaccer Product Copilot.md |

---

## Section 1: Functional Requirements

### 1.1 Use Cases in Scope (Phase 1 MVP)

The following 4 use cases are in scope for Phase 1:

#### UC-01: Roadmap Signal Synthesis
- System ingests noisy JSD (Jira Service Desk) data and synthesizes structured signals
- Automatically classifies tickets as **bug**, **enhancement**, or **configuration/support query**
- Maps tickets to product/solution areas with confidence scoring
- Clusters themes and surfaces emerging patterns
- Human override mechanism for classification corrections
- Source-backed citations mandatory on all outputs

#### UC-02: Roadmap Gap Detection
- Users query: "Are customers asking for feature X, and is it already planned?"
- Copilot evaluates demand signals from JSD and KLAS against Jira Ideas (IPD)
- Returns gap analysis with supporting evidence
- **Source of Truth**: Jira Ideas (IPD) — target quarter and completion status take precedence
- PRDs provide supporting context but do not override Jira planning metadata

#### UC-03: Lost Deal Analysis
- Users query: "Analyze recent lost deals for [product area] and identify top drivers"
- Copilot synthesizes loss reasons from Salesforce CRM signals and transcripts (where available)
- Outputs: recurring product gaps, competitive patterns, persona-specific objections, trend view over time
- Source-backed evidence with citations

#### UC-04: Executive Insight Generation
- On-demand synthesis for executive leadership
- Outputs: QoQ complaint themes, rising risk areas, competitive pressure signals, investment signals
- Designed for product strategy and executive consumption
- Source citations mandatory

**Out of Scope (Phase 1)**:
- Pre-Call Customer Intelligence (UC-1 from PR/FAQ)
- Competitive & Market Brief (UC-4 from PR/FAQ)
- Real-time in-call assistance (explicit non-goal)
- Sales persona access (P1 — future phase)

---

### 1.2 Data Sources

The following data sources are in scope for Phase 1:

| # | Source | Purpose | Connectivity | Owner |
|---|---|---|---|---|
| DS-01 | Salesforce | Brand-to-solution mapping, CRM signals, lost deal data | TBD (pending IT) | Rishabh Garg |
| DS-02 | JIRA IPD (Jira Ideas) | Roadmap source of truth — planned features, target quarters | JIRA API | Pankaj Ranjan |
| DS-03 | JIRA JSD (Service Desk) | Customer requests, bug/enhancement signals | JIRA API | Pankaj Ranjan |
| DS-04 | KLAS | Customer feedback verbatims | TBD (pending IT) | Aniket Shukla |
| DS-05 | Confluence — PRDs | Product requirement documents, feature context | Confluence API | TBD |
| DS-06 | Confluence — Release Notes | GA release notes (page: GA Release Notes) | Confluence API | TBD |
| DS-07 | Google Drive — Long Term Roadmap | Strategic roadmap documents | Google Drive API | TBD |
| DS-08 | Google Drive — User Guides | Product user guides | Google Drive API | TBD |
| DS-09 | Google Drive — PRSM | PRSM documents | Google Drive API | TBD |

**Not in Scope (Phase 1)**:
- Mindtickle transcripts
- Demo videos for GA releases
- Competitive web crawl

**Data Freshness**: Daily refresh cadence across all primary sources.

**Customer Identity Resolution**:
- Centralized mapping document to resolve identity conflicts across Salesforce and JSD
- Deterministic matching where available; confidence-scored inference otherwise
- Continuous improvement via human review

---

### 1.3 Data Enrichment Pipeline (Critical — Priority)

All ingested data MUST go through an enrichment layer:

| Enrichment | Description |
|---|---|
| Bug vs. Enhancement Classification | Automated classification with confidence scoring + human override |
| Product/Solution Inference | Map signals to product area/solution |
| Theme Clustering | Group semantically similar signals |
| Persona & Topic Extraction | Identify referenced personas and topics |
| Sentiment Analysis | Sentiment scoring on feedback signals |

---

### 1.4 Knowledge Layer Requirements

- **Hybrid Search**: Combine semantic (vector) search with keyword (BM25/full-text) search
- **Source-Level Permissions**: Data segregation by source type
- **Mandatory Citations**: Every Copilot response MUST include citations with source references
- **Freshness Tracking**: Track data staleness per source; surface freshness metadata on responses
- **Vector Store**: pgvector (PostgreSQL extension)

---

### 1.5 User Interface

- **Primary Interface**: Web application — browser-based chat UI
- **Target Personas (Phase 1)**: Product leaders, Product Managers, Product Strategy/Ops, Executive Leadership
- **Interaction Model**: Natural-language query → synthesized response with citations
- **Authentication**: No authentication required (internal network only — PoC phase)

---

### 1.6 Extensibility

- Additional data sources can be onboarded via a standardized ingestion pipeline without architecture changes (UC-7 from PR/FAQ)
- Build-via-Claude-Agent capability (UC-8 from PR/FAQ): Users can approve features to build within the portal, triggering automated development — **this is a future phase capability; architecture must not block it**

---

## Section 2: Non-Functional Requirements

### 2.1 Performance

| Metric | Target |
|---|---|
| Query Response Latency | Up to 30 seconds (acceptable for complex synthesis queries) |
| Concurrent Users (Phase 1) | < 20 (pilot — product leadership only) |
| Data Refresh Cadence | Daily (all primary sources) |

### 2.2 Technology Stack

| Layer | Technology |
|---|---|
| LLM Backend | Truefoundary API with claude LLM, need to take baseurl and API key as input env controllable elements |
| Backend Language | Python |
| Backend Framework | FastAPI (preferred for async/performance) or Flask |
| Vector Store | pgvector (PostgreSQL extension) or any open source vector store like milvus |
| Containerization | Docker + Kubernetes |
| Deployment Target | Local (development environment — Phase 1 POC) |

### 2.3 Scalability

- Architecture must support elastic scale for future org-wide rollout (100–500 users)
- pgvector selected for simplicity; migration path to dedicated vector DB must be considered for scale
- Kubernetes ensures horizontal scaling capability

### 2.4 Security

Security extension is **ENABLED** — all 15 SECURITY rules enforced as blocking constraints.

| Rule | Requirement |
|---|---|
| SECURITY-01 | Encryption at rest (pgvector/Postgres) + TLS in transit |
| SECURITY-02 | Access logging on all API gateways and load balancers |
| SECURITY-03 | Structured application logging; no PII/secrets in logs |
| SECURITY-04 | HTTP security headers on web application |
| SECURITY-05 | Input validation on all API endpoints; parameterized queries |
| SECURITY-06 | Least-privilege IAM roles per service |
| SECURITY-07 | Restrictive network config; no open inbound except 80/443 |
| SECURITY-08 | **Note**: Authentication is "no auth — internal network only" for PoC. This is a documented exception to the deny-by-default rule. All endpoints are treated as internal-only. Must be revisited before production. |
| SECURITY-09 | No default credentials; generic error messages; no stack traces to users |
| SECURITY-10 | Dependency pinning; lock files committed; vulnerability scanning in CI |
| SECURITY-11 | Rate limiting on public-facing endpoints; security logic isolated |
| SECURITY-12 | No hardcoded credentials; secrets via secrets manager |
| SECURITY-13 | No unsafe deserialization; CI/CD integrity controls |
| SECURITY-14 | Alerting on auth failures and authorization violations; 90-day log retention |
| SECURITY-15 | Explicit error handling on all external calls; global error handler; fail closed |

**Known Security Trade-Off**: Q4 specifies no authentication for the PoC (internal network only). This is an accepted risk for the pilot phase with <20 users. A documented exception applies to SECURITY-08. This MUST be revisited before any production deployment.

### 2.5 Reliability & Data Integrity

- Jira Ideas (IPD) is the authoritative roadmap source of truth — conflicts resolved in its favor
- All responses must include source citations for auditability
- Classification model operates with confidence scoring + human override
- Data audit trail: critical data modifications must be logged (SECURITY-13)

### 2.6 Maintainability

- Modular ingestion pipeline per data source (new sources onboardable without architecture changes)
- Clear separation between ingestion, enrichment, knowledge, and query layers
- Python codebase with clear package structure

---

## Section 3: Constraints & Assumptions

### Constraints

| ID | Constraint |
|---|---|
| C-01 | Connectivity for Mindtickle |
| C-02 | No real-time in-call assistance in Phase 1 |
| C-03 | Deployment is local for Phase 1 POC — production deployment architecture TBD |
| C-04 | No authentication in Phase 1 (internal network only) — accepted PoC risk |
| C-05 | Competitive & Market Brief use case is out of scope for Phase 1 |

### Assumptions

| ID | Assumption |
|---|---|
| A-01 | JIRA API credentials and access will be provisioned by IT (owner: Pankaj Ranjan) |
| A-02 | Confluence API access will be provisioned for Release Notes and PRDs pages |
| A-03 | Google Drive service account access will be provisioned for roadmap/PRSM documents |
| A-04 | Salesforce read-only API access will be provisioned (owner: Rishabh Garg) |
| A-05 | KLAS API or export access will be provisioned (owner: Aniket Shukla) |
| A-06 | Internal engineering team (Innovaccer) owns the build |
| A-07 | truefoundary API key will be provisioned for the LLM backend |

---

## Section 4: Success Metrics

### Adoption
- Weekly active product users
- Query volume per use case
- % of roadmap reviews using Copilot

### Impact
- Reduction in roadmap synthesis time
- Reduction in lost deal insight latency
- VOC coverage increase

### Quality
- Citation usage rate (target: 100% of responses)
- Classification accuracy (bug/enhancement/support)
- User trust score

---

## Section 5: Out of Scope (Phase 1)

- Pre-Call Customer Intelligence
- Competitive & Market Brief
- Mindtickle transcript ingestion
- Demo video ingestion
- Real-time in-call assistance
- Sales persona access
- Production deployment / cloud hosting
- Build-via-Claude-Agent UI capability (UC-08 — future phase)
- Slack bot interface

---

## Section 6: Delivery

| Field | Value |
|---|---|
| **Timeline** | Urgent — begin immediately, deliver working POC |
| **Engineering Owner** | Internal Innovaccer engineering team |
| **Deployment Phase 1** | Local development environment |
| **Data Retention** | Indefinite (retain all historical data) |
