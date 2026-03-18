# Domain Entities — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Entity: RawSignal

Represents a normalized signal ingested from JIRA JSD, KLAS, or Salesforce.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Internal primary key (auto-generated) |
| `source_id` | String | Yes | Original ID from the source system (e.g., JSD ticket key "JSD-1234") |
| `source_type` | Enum | Yes | Source system: `JIRA_JSD`, `KLAS`, `SALESFORCE` |
| `raw_text` | Text | Yes | Full raw text content of the signal |
| `created_at` | DateTime | Yes | Original creation timestamp in the source system |
| `updated_at` | DateTime | Yes | Last update timestamp in the source system |
| `ingested_at` | DateTime | Yes | Timestamp when this record was written to the DB (set by connector) |
| `is_enriched` | Boolean | Yes | False until EnrichmentService processes this record |

**Uniqueness constraint**: `(source_id, source_type)` — used for upsert on re-ingestion.

**Indexes**: `(source_type, updated_at)` for incremental fetch queries; `(is_enriched)` for enrichment queue.

---

## Entity: RawDocument

Represents a normalized document ingested from Confluence, Google Drive, or JIRA IPD.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Internal primary key (auto-generated) |
| `doc_id` | String | Yes | Original document ID from the source system |
| `source_type` | Enum | Yes | Source: `CONFLUENCE`, `GOOGLE_DRIVE`, `JIRA_IPD` |
| `title` | String | Yes | Document title |
| `content_text` | Text | Yes | Full plain-text content (max 100,000 chars; truncated with marker if exceeded) |
| `source_url` | String | No | URL to the original document (for citation) |
| `author` | String | No | Author or last editor of the document |
| `last_modified` | DateTime | Yes | Last modified timestamp in the source system |
| `version` | String | No | Source version identifier (used for skip-if-unchanged logic) |
| `metadata` | JSON | No | Source-specific extra fields (e.g., Confluence space key, Drive folder name) |
| `ingested_at` | DateTime | Yes | Timestamp when this record was written to the DB |
| `is_indexed` | Boolean | Yes | False until KnowledgeIndexingService indexes this document |

**Uniqueness constraint**: `(doc_id, source_type)` — used for upsert.

**Version check**: If `stored_version == current_version`, skip re-ingestion (Confluence and Google Drive).

---

## Entity: IngestionRun

Records the result of each connector execution.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Primary key |
| `source_name` | String | Yes | Connector name (e.g., `JIRA_JSD`, `SALESFORCE`) |
| `run_type` | Enum | Yes | `SCHEDULED` or `MANUAL` |
| `started_at` | DateTime | Yes | When the run started |
| `completed_at` | DateTime | No | When the run finished (null if still running) |
| `status` | Enum | Yes | `RUNNING`, `SUCCESS`, `FAILED`, `PARTIAL` |
| `records_fetched` | Integer | No | Number of records pulled from source |
| `records_upserted` | Integer | No | Number of records written/updated in DB |
| `error_stage` | String | No | Stage where failure occurred (`connection`, `fetch`, `normalize`, `write`) |
| `error_message` | String | No | Human-readable error description (no stack traces, no credentials) |

---

## Entity: SourceFreshness

Tracks the freshness state of each data source.

| Field | Type | Required | Description |
|---|---|---|---|
| `source_name` | String | Yes | Primary key — connector name |
| `last_successful_run_at` | DateTime | No | Timestamp of the last successful ingestion run |
| `last_run_at` | DateTime | No | Timestamp of the most recent run (used as `since` for incremental fetch) |
| `status` | Enum | Yes | `FRESH`, `STALE`, `NEVER_RUN` |
| `is_stale` | Boolean | Yes | True if `last_successful_run_at` > 24 hours ago |

---

## Entity: CustomerIdentityMap

Static crosswalk file (CSV/JSON) mapping Salesforce accounts to JSD customers. Loaded into memory at connector startup.

| Field | Type | Description |
|---|---|---|
| `sf_account_id` | String | Salesforce Account ID |
| `sf_account_name` | String | Salesforce Account name (used for case-insensitive matching) |
| `jsd_customer_id` | String | Jira Service Desk customer/organization ID |
| `jsd_customer_name` | String | JSD customer name |
| `match_type` | Enum | `DETERMINISTIC` (exact match) or `INFERRED` (confidence-scored) |
| `confidence_score` | Float | 0.0–1.0; 1.0 for deterministic matches |

**Storage**: Static file at `ingestion/data/customer_identity_map.csv` (checked into repo, manually maintained).

---

## Enumerations

### SourceType
```
JIRA_JSD     — Jira Service Desk tickets
JIRA_IPD     — Jira Ideas (Product roadmap)
KLAS         — KLAS customer feedback verbatims
SALESFORCE   — Salesforce CRM opportunity data
CONFLUENCE   — Confluence pages (Release Notes, PRDs)
GOOGLE_DRIVE — Google Drive documents (Roadmap, User Guides, PRSM)
```

### IngestionStatus
```
RUNNING   — Run is currently executing
SUCCESS   — All records fetched and written successfully
FAILED    — Run failed; no records written
PARTIAL   — Some records written; some failed (e.g., access-denied files in Drive)
```

### FreshnessStatus
```
FRESH      — Last successful run within 24 hours
STALE      — Last successful run > 24 hours ago
NEVER_RUN  — No successful run has ever completed for this source
```

---

## Entity Relationships

```
SourceFreshness (1) -----> (many) IngestionRun
    source_name                source_name (FK)

IngestionRun (1) -----> (many) RawSignal
    writes to ingested_signals table on SUCCESS

IngestionRun (1) -----> (many) RawDocument
    writes to ingested_documents table on SUCCESS

CustomerIdentityMap (static file)
    loaded by SalesforceConnector at runtime
    used to enrich RawSignal.metadata with matched JSD customer ID
```
