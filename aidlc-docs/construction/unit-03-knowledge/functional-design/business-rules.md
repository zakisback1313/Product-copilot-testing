# Business Rules — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Indexing Rules

### BR-KNW-001: Skip Already-Indexed Records
- **Rule**: Before indexing any signal or document, check `IndexingStatus` for the record.
- **Behavior**: If `status = INDEXED`, skip — do not call `LLMService.get_embedding()` or Milvus upsert.
- **Rationale**: Q3=B — index once, never update. Prevents duplicate embeddings and unnecessary LLM calls.
- **Exception**: Records with `status = FAILED` are **not** skipped — they are retried on next indexing run.

---

### BR-KNW-002: Paragraph-Level Document Chunking
- **Rule**: Split `RawDocument.raw_text` on `"\n\n"` (double newline) to produce chunks.
- **Behavior**: Each non-empty chunk becomes one Milvus record in `documents_index` with its own embedding.
- **Edge cases**:
  - Chunks that are empty or contain only whitespace are discarded.
  - A document with no `"\n\n"` separators is indexed as a single chunk (chunk_index=0).
- **Rationale**: Q2=C — paragraph-level granularity balances retrieval precision vs. Milvus record count.

---

### BR-KNW-003: Full Enrichment Metadata in Milvus Signal Record
- **Rule**: Every signal indexed into `signals_index` MUST include all enrichment metadata as Milvus fields:
  `signal_id`, `source_name`, `signal_type`, `product_area`, `theme_cluster_id`, `sentiment_label`, `sentiment_score`, `personas` (JSON string), `topics` (JSON string), `indexed_at`.
- **Behavior**: If a field is missing from enrichment tables (e.g., persona extraction was not run), store a null/empty-string default — do not skip indexing.
- **Defaults**:
  - `signal_type`: `"OTHER"` if `SignalClassification` not found
  - `product_area`: `"UNKNOWN"` if `SignalProductMapping` not found
  - `theme_cluster_id`: `""` if no `SignalThemeAssignment`
  - `sentiment_label`: `"NEUTRAL"`, `sentiment_score`: `0.0` if no `SignalSentiment`
  - `personas`: `"[]"`, `topics`: `"[]"` if no `SignalPersonaExtraction`
- **Rationale**: Q1=E — all fields needed for downstream filter operations in UNIT-04.

---

### BR-KNW-004: Milvus Auto-Select Index
- **Rule**: Use Milvus default index configuration (`AUTOINDEX`) for both collections.
- **Behavior**: Do not specify `IndexType` or `MetricType` in collection schema — let Milvus choose.
- **Rationale**: Q4=D — PoC simplicity; Milvus hosted default is sufficient for <20 concurrent users.

---

### BR-KNW-005: Dual Indexing Trigger
- **Rule**: Indexing MUST be triggerable via two paths:
  1. `EnrichmentService` calls `KnowledgeIndexingService.index_for_source(source_name)` after each enrichment run completes successfully (automatic).
  2. Admin API `POST /admin/sources/{source_name}/reindex` calls `KnowledgeIndexingService.index_for_source(source_name)` (manual).
- **Behavior**: Both paths execute the same indexing logic — no difference in behavior.
- **Rationale**: Q5=D.

---

### BR-KNW-015: Milvus Retry on Failure
- **Rule**: All Milvus upsert/insert calls MUST be wrapped in a retry policy: 3 attempts with exponential backoff (2s, 4s, 8s).
- **Behavior after exhaustion**: Write `IndexingStatus(status=FAILED, error_message=sanitized_error)`, log ERROR, increment `attempt_count`, and **continue** to the next record. Do not raise — do not halt the indexing pipeline.
- **Failure condition**: `MilvusException`, `ConnectionRefusedError`, or any OS-level connection error.
- **Rationale**: Q15=B — transient Milvus unavailability should not block the entire ingestion/enrichment pipeline.

---

## Hybrid Search Rules

### BR-KNW-006: ILIKE Keyword Search
- **Rule**: Keyword search is implemented as a PostgreSQL `ILIKE '%<query>%'` match against `raw_text` on both `ingested_signals` and `ingested_documents`.
- **Behavior**: Returns all matching rows (no BM25 score). Rank is the row position in result set ordered by `created_at DESC`.
- **Rationale**: Q6=B — PoC simplicity. No BM25 library or `tsvector` setup required.

---

### BR-KNW-007: Reciprocal Rank Fusion with k=60
- **Rule**: When fusing semantic and keyword results, use RRF with `k=60`.
- **Formula**: `rrf_score(d) = Σ 1 / (60 + rank_in_list_i)` across all lists containing `d`.
- **Behavior**:
  - Documents appearing in both lists accumulate RRF contributions from both.
  - Final ranking is descending by `rrf_score`.
  - Deduplication: if a record appears in both lists, merge into one result keeping the higher `semantic_score` and `keyword_rank` from each.
- **Rationale**: Q7=A — k=60 is the standard RRF default providing stable re-ranking.

---

### BR-KNW-008: Search Filter Fields
- **Rule**: `HybridSearchEngine.search()` MUST support the following optional filters via `SearchFilters`:
  - `source_name: str | None` — filter by data source (e.g., `"JIRA"`)
  - `signal_type: str | None` — filter by classification (`"BUG"`, `"ENHANCEMENT"`, `"SUPPORT"`, `"OTHER"`)
  - `product_area: str | None` — filter by product area label
  - `date_range: tuple[datetime, datetime] | None` — filter by `created_at` (signals) or `indexed_at` (Milvus)
- **Behavior**: Unset (None) filters are not applied — search is unfiltered on that dimension.
- **Rationale**: Q8=C — these filters are required for use-case-specific queries in UNIT-04.

---

### BR-KNW-016: NoResultsFoundError on Empty Results
- **Rule**: If both semantic and keyword search return zero results (after fusion), `HybridSearchEngine.search()` MUST raise `NoResultsFoundError`.
- **Behavior**: The caller (UNIT-04) catches `NoResultsFoundError` and returns a user-friendly message (e.g., "No relevant data found for your query").
- **Rationale**: Q16=B — explicit error signal preferred over returning empty list; prevents caller from calling LLM with empty context.

---

## Citation Rules

### BR-KNW-009: Numeric Inline Citation Markers
- **Rule**: Inline citation markers use numeric format: `[1]`, `[2]`, `[3]` etc.
- **Behavior**: Marker numbering is assigned sequentially based on the order citations appear in the search result list (most relevant first = `[1]`).
- **Injection**: Markers are injected into the LLM synthesis response by UNIT-04. UNIT-03 produces the ordered citation list — UNIT-04 is responsible for weaving markers into response text.
- **Rationale**: Q9=A — standard academic-style citation format.

---

### BR-KNW-010: Sources Section Content
- **Rule**: Each entry in the Sources section MUST include only: source system name + record ID.
- **Format**: `[{i}] {source_name} | {record_id}`
- **Example**: `[1] JIRA | 3f2d1a7c-8b4e-4c9a-a1b2-c3d4e5f60000`
- **Rationale**: Q10=A — minimal metadata for PoC. Full title/URL lookup adds complexity deferred to post-PoC.

---

### BR-KNW-011: Raise Error on Missing Citation Source
- **Rule**: If `validate_citations()` finds that a cited `record_id` does not exist in `ingested_signals` or `ingested_documents`, it MUST raise `CitationValidationError`.
- **Behavior**: `CitationValidationError` is a system-level exception — it indicates a data integrity issue (record purged after search).
- **Caller responsibility**: UNIT-04 handles `CitationValidationError` by logging an error and returning a user-facing message indicating the citation could not be validated.
- **Rationale**: Q11=C — missing citations indicate a data consistency problem that should be surfaced, not silently suppressed.

---

## Freshness Rules

### BR-KNW-012: 24-Hour Staleness Threshold
- **Rule**: A source is considered stale if `now_utc - last_refreshed_at > 24 hours`.
- **Behavior**: `is_stale` is recomputed on each call to `get_freshness()` or `is_stale()`. The `source_freshness.is_stale` column is updated on each call to `record_refresh()`.
- **Unknown source**: If `source_name` has no entry in `source_freshness`, treat as stale (`is_stale=True`).
- **Rationale**: Q12=A — 24h matches the daily ingestion schedule.

---

### BR-KNW-013: Exact UTC Timestamp in Freshness Label
- **Rule**: The freshness label displayed to users MUST use the format: `"Data as of YYYY-MM-DD HH:MM UTC"`.
- **Example**: `"Data as of 2026-03-17 14:00 UTC"`
- **Behavior**: Formatted from `SourceFreshness.last_refreshed_at` (UTC). No timezone conversion — always display UTC.
- **Display location**: Appended by UNIT-04 to the synthesized response, one line per source referenced in the search results.
- **Rationale**: Q13=A — unambiguous, machine-readable timestamp over relative labels.

---

### BR-KNW-014: Dual Freshness Storage
- **Rule**: `FreshnessTracker.record_refresh()` MUST write to BOTH:
  1. `source_freshness` (upsert) — per-source summary for fast `is_stale()` checks.
  2. `freshness_runs` (insert) — append-only audit log for historical tracking.
- **Behavior**: Both writes happen in the same database transaction. If either fails, both are rolled back.
- **Rationale**: Q14=C — summary table for operational lookups, audit table for admin dashboard history.
