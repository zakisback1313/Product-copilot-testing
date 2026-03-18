# Domain Entities — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Overview

UNIT-03 owns two PostgreSQL tables (`indexing_status`, `source_freshness`) and one append-only audit table (`freshness_runs`), plus two Milvus collections (`signals_index`, `documents_index`). The layer is read-only with respect to UNIT-01 and UNIT-02 data — it reads `ingested_signals`, `ingested_documents`, and all enrichment tables, then maintains its own index and freshness state.

---

## PostgreSQL Entities

### Entity: IndexingStatus

Tracks whether a signal or document has been indexed into Milvus (Q3=B: skip if already indexed).

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Primary key |
| `record_id` | UUID | Yes | FK to `ingested_signals.id` or `ingested_documents.id` |
| `record_type` | Enum | Yes | `SIGNAL` or `DOCUMENT` |
| `status` | Enum | Yes | `PENDING`, `INDEXED`, `FAILED` |
| `milvus_pk` | BigInt | No | Milvus primary key assigned at insert (for delete/lookup) |
| `indexed_at` | DateTime | No | UTC timestamp when successfully indexed |
| `error_message` | String | No | Sanitized error string if status is `FAILED` (max 200 chars) |
| `attempt_count` | Integer | Yes | Number of indexing attempts (default 1) |

**Primary key**: `id` (composite unique on `record_id` + `record_type`).

---

### Entity: SourceFreshness

Per-source summary table — one row per source name, overwritten on each successful refresh (Q14=C: per-source summary table).

| Field | Type | Required | Description |
|---|---|---|---|
| `source_name` | String | Yes | Primary key — e.g., `"JIRA"`, `"Salesforce"`, `"KLAS"`, `"Confluence"`, `"Google Drive"` |
| `last_refreshed_at` | DateTime | Yes | UTC timestamp of the most recent successful refresh |
| `record_count` | Integer | Yes | Number of records ingested in the most recent refresh |
| `is_stale` | Boolean | Yes | True if `now() - last_refreshed_at > 24 hours` (BR-KNW-012) |

**Primary key**: `source_name`.

---

### Entity: FreshnessRun

Append-only audit log — each successful refresh appends a new row (Q14=C: per-run audit table).

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Primary key |
| `source_name` | String | Yes | FK to `source_freshness.source_name` |
| `refreshed_at` | DateTime | Yes | UTC timestamp of this refresh |
| `record_count` | Integer | Yes | Number of records ingested in this refresh run |
| `triggered_by` | Enum | Yes | `SCHEDULED` or `MANUAL` |

---

## Milvus Collections

### Collection: signals_index

Stores vector embeddings for all enriched signals (COMP-14, STR-011).

**Schema**:

| Field | Type | Description |
|---|---|---|
| `pk` | Int64 (auto) | Milvus auto-assigned primary key |
| `signal_id` | VarChar(36) | UUID of the source `ingested_signals` record |
| `embedding` | FloatVector(1536) | Embedding from LLMService (Truefoundry model) |
| `source_name` | VarChar(64) | e.g., `"JIRA"`, `"Salesforce"`, `"KLAS"` |
| `signal_type` | VarChar(16) | `"BUG"`, `"ENHANCEMENT"`, `"SUPPORT"`, `"OTHER"` |
| `product_area` | VarChar(128) | From enrichment `signal_product_mappings` |
| `theme_cluster_id` | VarChar(36) | UUID of assigned theme cluster |
| `sentiment_label` | VarChar(16) | `"POSITIVE"`, `"NEGATIVE"`, `"NEUTRAL"`, `"MIXED"` |
| `sentiment_score` | Float | -1.0 to 1.0 |
| `personas` | VarChar(512) | JSON-serialized list of extracted persona strings |
| `topics` | VarChar(512) | JSON-serialized list of extracted topic strings |
| `indexed_at` | Int64 | Unix timestamp (ms) for range filtering |

**Index**: Milvus auto-select (Q4=D). Metric: cosine similarity (IP normalized).

---

### Collection: documents_index

Stores vector embeddings for paragraph-level document chunks (COMP-14, STR-011, Q2=C).

**Schema**:

| Field | Type | Description |
|---|---|---|
| `pk` | Int64 (auto) | Milvus auto-assigned primary key |
| `document_id` | VarChar(36) | UUID of the source `ingested_documents` record |
| `chunk_index` | Int32 | Chunk sequence number within the document (0-based) |
| `embedding` | FloatVector(1536) | Embedding of this paragraph chunk |
| `source_name` | VarChar(64) | e.g., `"Confluence"`, `"Google Drive"` |
| `chunk_text` | VarChar(2048) | The raw paragraph text (for citation display) |
| `indexed_at` | Int64 | Unix timestamp (ms) |

**Chunking strategy**: Split document `raw_text` on double newline (`\n\n`). Empty or whitespace-only chunks are discarded (Q2=C).

**Index**: Milvus auto-select (Q4=D).

---

## Value Objects (in-memory, not persisted)

### SearchResult

Returned by `HybridSearchEngine.search()`.

| Field | Type | Description |
|---|---|---|
| `record_id` | UUID | Signal or document ID |
| `record_type` | Enum | `SIGNAL` or `DOCUMENT` |
| `source_name` | String | Source system name |
| `raw_text` | String | Signal text or document chunk text |
| `semantic_score` | Float | ANN similarity score (0.0–1.0) |
| `keyword_rank` | Integer | Rank from ILIKE keyword search (None if no keyword hit) |
| `rrf_score` | Float | Final Reciprocal Rank Fusion score (BR-KNW-007) |
| `metadata` | Dict | Source-specific metadata (product_area, signal_type, etc.) |

---

### Citation

Single citation entry.

| Field | Type | Description |
|---|---|---|
| `marker` | String | Inline marker text e.g. `"[1]"` |
| `source_name` | String | Source system name e.g. `"JIRA"` |
| `record_id` | UUID | Signal or document ID (BR-KNW-010) |
| `is_valid` | Boolean | False if source no longer exists in DB (BR-KNW-011) |

---

### CitationBundle

| Field | Type | Description |
|---|---|---|
| `citations` | list[Citation] | Ordered list of all citations |
| `sources_section` | String | Formatted markdown Sources section |

---

### FreshnessStatus

| Field | Type | Description |
|---|---|---|
| `source_name` | String | Source system name |
| `last_refreshed_at` | DateTime | UTC timestamp |
| `is_stale` | Boolean | True if > 24h since last refresh |
| `display_label` | String | Formatted: `"Data as of YYYY-MM-DD HH:MM UTC"` (BR-KNW-013) |

---

### IndexingResult

| Field | Type | Description |
|---|---|---|
| `attempted` | Integer | Total records attempted |
| `indexed` | Integer | Records successfully indexed |
| `skipped` | Integer | Records already indexed (skip-if-indexed policy) |
| `failed` | Integer | Records that failed indexing |

---

## Enumerations

### RecordType
```
SIGNAL   — Record from ingested_signals (JSD, KLAS, Salesforce)
DOCUMENT — Record from ingested_documents (Confluence, Google Drive, JIRA IPD)
```

### IndexingStatusEnum
```
PENDING — Not yet indexed
INDEXED — Successfully indexed into Milvus
FAILED  — Indexing failed after retry exhaustion
```

### FreshnessTrigger
```
SCHEDULED — Triggered by APScheduler ingestion run
MANUAL    — Triggered via admin API endpoint
```

---

## Entity Relationships

```
RawSignal (1) -------> (0..1) IndexingStatus [SIGNAL]
RawDocument (1) -----> (0..1) IndexingStatus [DOCUMENT]

IndexingStatus [SIGNAL]   -------> signals_index [Milvus pk]
IndexingStatus [DOCUMENT] -------> documents_index [Milvus pk]

SourceFreshness (1) -----> (many) FreshnessRun
```
