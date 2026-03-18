# Unit of Work Dependencies — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Units Generation

---

## Dependency Matrix

| Unit | Depends On | Blocks |
|---|---|---|
| UNIT-01: Data Ingestion | PostgreSQL (external), External APIs (JIRA, SF, KLAS, Confluence, GDrive) | UNIT-02 |
| UNIT-02: Enrichment Pipeline | UNIT-01 (ingested data), `llm/` (LLM Service), PostgreSQL | UNIT-03 |
| UNIT-03: Knowledge Layer | UNIT-02 (enriched data), `llm/` (LLM Service), Milvus (external), PostgreSQL | UNIT-04 |
| UNIT-04: Query API + LLM | UNIT-03 (search + citations + freshness), UNIT-01 (scheduler for admin refresh), `llm/` | UNIT-05 |
| UNIT-05: Web UI + Admin | UNIT-04 (REST API endpoints) | — |
| `llm/` (shared) | Truefoundary API (external) | UNIT-02, UNIT-03, UNIT-04 |

---

## Implementation Sequence

```
UNIT-01                  UNIT-02                  UNIT-03
Data Ingestion  ------>  Enrichment     ------>  Knowledge Layer
(connectors +           Pipeline                 (Milvus index +
 scheduler)             (classify/map/           hybrid search +
                         cluster/etc.)           citations)
                                                      |
                                                      v
                                                 UNIT-04
                                                 Query API +
                                                 LLM Integration
                                                 (FastAPI + handlers)
                                                      |
                                                      v
                                                 UNIT-05
                                                 Web UI +
                                                 Admin Dashboard
                                                 (React)
```

**Critical path**: UNIT-01 → UNIT-02 → UNIT-03 → UNIT-04 → UNIT-05 (strictly sequential)

---

## Shared Module: `llm/`

The `llm/` module is a **shared dependency** used by Units 02, 03, and 04. It must be implemented as part of **UNIT-02** (the first unit to call it), but treated as a standalone module from the start.

| Used by | LLM calls |
|---|---|
| UNIT-02 Enrichment | classify, map_product, extract_personas, analyze_sentiment, generate_cluster_label, generate_embedding |
| UNIT-03 Knowledge | generate_embedding (for indexing and query) |
| UNIT-04 Query API | synthesize (4 use case prompts) |

---

## Integration Points

| From | To | Integration Type | Notes |
|---|---|---|---|
| UNIT-01 → UNIT-02 | `ingested_signals` + `ingested_documents` tables | Shared PostgreSQL DB | UNIT-02 reads what UNIT-01 writes |
| UNIT-02 → UNIT-03 | `enrichment_metadata` table | Shared PostgreSQL DB | UNIT-03 reads enriched records for indexing |
| UNIT-03 → UNIT-04 | COMP-12 HybridSearch, COMP-15 CitationEngine, COMP-16 FreshnessTracker | Python module imports | UNIT-04 imports and calls knowledge layer modules |
| UNIT-01 → UNIT-04 | COMP-06 IngestionScheduler | Python module import | Admin API calls scheduler for manual refresh |
| UNIT-04 → UNIT-05 | REST API (`/query`, `/admin/*`) | HTTP JSON | React frontend calls FastAPI |
| All → `llm/` | LLMService | Python module import | Shared client, imported per unit |

---

## Testing Checkpoints

| After | Validate |
|---|---|
| UNIT-01 complete | All 5 connectors can fetch from their respective sources; `ingested_signals` and `ingested_documents` tables populated; freshness timestamps updated |
| UNIT-02 complete | All enrichment fields populated in `enrichment_metadata`; classification accuracy spot-checked; override mechanism works |
| UNIT-03 complete | Milvus collections populated; hybrid search returns relevant results for test queries; citations correctly reference indexed source IDs |
| UNIT-04 complete | All 4 use case endpoints return valid cited responses within 30s; admin endpoints return correct source status; manual refresh triggers ingestion |
| UNIT-05 complete | Chat UI renders responses with citations; admin dashboard shows correct data; "Refresh Now" triggers ingestion run |

---

## Risk by Unit

| Unit | Risk Level | Key Risks |
|---|---|---|
| UNIT-01 | High | 5 external APIs with TBD connectivity; KLAS scraping approach unconfirmed; Salesforce OAuth2 provisioning pending |
| UNIT-02 | Medium | LLM classification accuracy; clustering quality; Truefoundary API availability |
| UNIT-03 | Medium | Milvus setup and schema design; hybrid search fusion tuning; citation validation logic |
| UNIT-04 | Medium | 30s latency SLA; query routing accuracy; LLM prompt engineering per use case |
| UNIT-05 | Low | React component implementation; API integration is straightforward once UNIT-04 is stable |
| `llm/` | High | Truefoundary API is a single point of failure; env config (`TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY`) must be validated early |
