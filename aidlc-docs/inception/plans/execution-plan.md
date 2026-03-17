# Execution Plan — Innovaccer Product Copilot

**Generated**: 2026-03-17
**Phase**: INCEPTION — Workflow Planning
**Project Type**: Greenfield

---

## Detailed Analysis Summary

### Change Impact Assessment

| Impact Area | Status | Description |
|---|---|---|
| User-facing changes | YES | New web chat UI, admin dashboard, natural-language query interface |
| Structural changes | YES | Entire new system — ingestion, enrichment, knowledge, query, UI layers |
| Data model changes | YES | New schemas: ingested signals, enrichment metadata, vector index, freshness tracking, audit |
| API changes | YES | New FastAPI backend — query endpoints, admin endpoints, ingestion trigger endpoints |
| NFR impact | YES | 30s latency budget, 15 security rules enforced, daily refresh, <20 concurrent users |

### Risk Assessment

| Dimension | Level | Notes |
|---|---|---|
| **Overall Risk** | High | Complex greenfield, multi-source integration, several TBD connectivity items |
| **Rollback Complexity** | Moderate | Local deployment — easy to reset; but data pipeline state requires re-ingestion |
| **Testing Complexity** | Complex | End-to-end flow: source → ingest → enrich → index → query → cite |
| **External Dependencies** | High | 5 data source API/access items pending IT provisioning |
| **LLM Dependency** | Medium | Truefoundary API (Claude) — baseurl + API key required; must be env-configurable |

### Key Unknowns (Risks to Address Early)

1. KLAS: Web scraping vs. export — connectivity approach TBD (owner: Aniket Shukla)
2. Salesforce: OAuth2 connected app provisioning (owner: Rishabh Garg)
3. Google Drive: Service account access to specific folders
4. Truefoundary API: Base URL and API key provisioning
5. Vector store choice: pgvector (simpler) vs. Milvus (more scalable) — needs decision

---

## Workflow Visualization

### Mermaid Diagram

```mermaid
flowchart TD
    Start(["User Request"])

    subgraph INCEPTION["INCEPTION PHASE"]
        WD["Workspace Detection<br/><b>COMPLETED</b>"]
        RE["Reverse Engineering<br/><b>SKIPPED</b>"]
        RA["Requirements Analysis<br/><b>COMPLETED</b>"]
        US["User Stories<br/><b>COMPLETED</b>"]
        WP["Workflow Planning<br/><b>IN PROGRESS</b>"]
        AD["Application Design<br/><b>EXECUTE</b>"]
        UG["Units Generation<br/><b>EXECUTE</b>"]
    end

    subgraph CONSTRUCTION["CONSTRUCTION PHASE"]
        FD["Functional Design<br/><b>EXECUTE per unit</b>"]
        NFRA["NFR Requirements<br/><b>EXECUTE per unit</b>"]
        NFRD["NFR Design<br/><b>EXECUTE per unit</b>"]
        ID["Infrastructure Design<br/><b>EXECUTE per unit</b>"]
        CG["Code Generation<br/><b>ALWAYS</b>"]
        BT["Build and Test<br/><b>ALWAYS</b>"]
    end

    subgraph OPERATIONS["OPERATIONS PHASE"]
        OPS["Operations<br/><b>PLACEHOLDER</b>"]
    end

    Start --> WD
    WD -.-> RE
    WD --> RA
    RA --> US
    US --> WP
    WP --> AD
    AD --> UG
    UG --> FD
    FD --> NFRA
    NFRA --> NFRD
    NFRD --> ID
    ID --> CG
    CG -.->|Next unit| FD
    CG --> BT
    BT -.-> OPS
    BT --> End(["Complete"])

    style WD fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RA fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style US fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style WP fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style CG fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style BT fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RE fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style OPS fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style AD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style UG fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style FD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style NFRA fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style NFRD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style ID fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style INCEPTION fill:#BBDEFB,stroke:#1565C0,stroke-width:3px,color:#000
    style CONSTRUCTION fill:#C8E6C9,stroke:#2E7D32,stroke-width:3px,color:#000
    style OPERATIONS fill:#FFF59D,stroke:#F57F17,stroke-width:3px,color:#000
    style Start fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000
    style End fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000

    linkStyle default stroke:#333,stroke-width:2px
```

### Text Alternative

```
INCEPTION PHASE:
  [DONE] Workspace Detection
  [SKIP] Reverse Engineering (greenfield — no existing code)
  [DONE] Requirements Analysis
  [DONE] User Stories (28 stories, 6 personas)
  [NOW ] Workflow Planning
  [NEXT] Application Design
  [NEXT] Units Generation

CONSTRUCTION PHASE (per unit):
  [EXEC] Functional Design
  [EXEC] NFR Requirements
  [EXEC] NFR Design
  [EXEC] Infrastructure Design
  [EXEC] Code Generation (always)
  [EXEC] Build and Test (always)

OPERATIONS PHASE:
  [----] Operations (placeholder)
```

---

## Phases to Execute

### INCEPTION PHASE

- [x] Workspace Detection — **COMPLETED**
- [x] Reverse Engineering — **SKIPPED** (Greenfield — no existing code)
- [x] Requirements Analysis — **COMPLETED**
- [x] User Stories — **COMPLETED** (28 stories, 6 personas)
- [x] Workflow Planning — **IN PROGRESS** (this document)
- [ ] Application Design — **EXECUTE**
  - **Rationale**: New greenfield system with 5+ major components across distinct layers (ingestion, enrichment, knowledge, API, UI). Component boundaries, service interfaces, and business rules need explicit design before code generation. High risk of scope creep or architecture drift without this.
- [ ] Units Generation — **EXECUTE**
  - **Rationale**: System decomposes into 5 distinct implementable units (see below) with clear boundaries and different technical concerns. Units allow parallel development and focused code generation per unit.

### CONSTRUCTION PHASE (Per Unit)

- [ ] Functional Design — **EXECUTE** (per unit)
  - **Rationale**: New data models required (signal schema, enrichment metadata, vector index schema, freshness tracking table). Complex business logic (classification, gap detection, lost deal synthesis). Each unit needs detailed design before coding.
- [ ] NFR Requirements — **EXECUTE** (per unit)
  - **Rationale**: 15 security rules enforced. Performance target (30s). Tech stack choices (Truefoundary API, pgvector vs. Milvus) need NFR-grounded decisions per unit.
- [ ] NFR Design — **EXECUTE** (per unit)
  - **Rationale**: NFR Requirements will execute; patterns (rate limiting, structured logging, encryption, input validation) must be incorporated into the design.
- [ ] Infrastructure Design — **EXECUTE** (per unit)
  - **Rationale**: Docker + Kubernetes deployment, PostgreSQL/pgvector or Milvus, FastAPI, secrets management — all need mapping to actual infrastructure resources per unit.
- [ ] Code Generation — **ALWAYS** (per unit)
- [ ] Build and Test — **ALWAYS**

### OPERATIONS PHASE

- [ ] Operations — **PLACEHOLDER** (future phase)

---

## Proposed Units of Work

The system decomposes into **5 units** for sequential implementation:

| Unit | Name | Scope | Depends On |
|---|---|---|---|
| **Unit 1** | Data Ingestion Service | All 9 source connectors (JIRA, Salesforce, KLAS, Confluence, Google Drive), scheduler, credential management | None — foundational |
| **Unit 2** | Enrichment Pipeline | Classification, product mapping, theme clustering, persona extraction, sentiment analysis | Unit 1 |
| **Unit 3** | Knowledge Layer | Vector store setup (pgvector/Milvus), hybrid search, indexing, freshness tracking, citation engine | Units 1 & 2 |
| **Unit 4** | Query API & LLM Integration | FastAPI backend, Truefoundary API integration, use case query handlers (4 use cases), response schema | Unit 3 |
| **Unit 5** | Web UI & Admin Dashboard | React chat interface, citation rendering, admin config UI, monitoring dashboard | Unit 4 |

**Implementation sequence**: Unit 1 → Unit 2 → Unit 3 → Unit 4 → Unit 5 (sequential — each depends on the previous)

---

## Success Criteria

| Criterion | Target |
|---|---|
| All 4 use cases queryable | Roadmap Synthesis, Gap Detection, Lost Deal Analysis, Executive Insights |
| All 9 data sources ingested | JIRA, Salesforce, KLAS, Confluence (x2), Google Drive (x3) |
| Response latency | ≤ 30 seconds for complex synthesis |
| Citation coverage | 100% of responses include source citations |
| Security rules | All 15 SECURITY rules compliant |
| Concurrent users | ≤ 20 (pilot) |
| Daily refresh | All sources refreshed daily |
| Admin dashboard | Ingestion status, freshness, health metrics visible |
