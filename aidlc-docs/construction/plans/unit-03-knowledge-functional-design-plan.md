# Functional Design Plan — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — Functional Design
**Unit Directory**: `knowledge/`
**Stories**: STR-011, STR-012, STR-013 (3 Must Have)
**Project Type**: Greenfield — Layered Monorepo

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-03: Knowledge Layer |
| Implementation Order | 3rd — depends on UNIT-01 (`ingested_signals`, `ingested_documents`) and UNIT-02 (enrichment metadata) |
| Components | COMP-12 (HybridSearchEngine), COMP-14 (MilvusIndexer), COMP-15 (CitationEngine), COMP-16 (FreshnessTracker), SVC-03 (KnowledgeIndexingService) |
| Database Tables Owned | `indexing_status`, `source_freshness` (PostgreSQL); `signals_index`, `documents_index` (Milvus collections) |
| External Dependencies | Milvus (via `pymilvus`), LLMService (COMP-13 for embedding generation) |
| Depends On | UNIT-01 signals/documents, UNIT-02 enrichment metadata |

---

## Story Traceability

| Story | Title | Priority | Component |
|---|---|---|---|
| STR-011 | Index enriched signals and documents into hybrid search store | Must Have | COMP-14 (MilvusIndexer), SVC-03 |
| STR-012 | Display data freshness indicators on Copilot responses | Must Have | COMP-16 (FreshnessTracker) |
| STR-013 | Include source citations in every Copilot response | Must Have | COMP-15 (CitationEngine) |

---

## Design Steps

- [x] **Step 1** — Define domain entities for Knowledge Layer
  - `IndexedSignal`, `IndexedDocument`, `IndexingStatus`, `SourceFreshness`
  - `SearchResult`, `CitationBundle`, `Citation`, `FreshnessStatus`
  - `CollectionStats`, `IndexingResult`

- [x] **Step 2** — Define business logic model
  - Indexing pipeline: how signals and documents flow from ingestion/enrichment to Milvus
  - Hybrid search flow: semantic (ANN) + keyword (BM25) → Reciprocal Rank Fusion
  - Citation lifecycle: build → validate → format
  - Freshness tracking: record refresh → compute staleness

- [x] **Step 3** — Define business rules
  - Indexing rules (skip already-indexed, upsert on re-index, chunking strategy for documents)
  - Search rules (minimum similarity threshold, filter logic, top-k limits)
  - Citation rules (inline marker format, source deduplication, deleted-source handling)
  - Freshness rules (staleness threshold, freshness label logic)

---

## Clarifying Questions

Please answer all `[Answer]:` tags below, then respond "done".

---

### Section 1: Indexing (MilvusIndexer / SVC-03)

**Q1**: When indexing signals into Milvus, what fields should be stored as metadata alongside the vector? Check all that apply:

A) `signal_id`, `source_name`, `signal_type` (Bug/Enhancement/Support)
B) `product_area`, `theme_cluster_id`
C) `sentiment_label`, `sentiment_score`
D) `personas`, `topics`
E) All of the above (A+B+C+D)

[Answer]:E

---

**Q2**: For documents (Confluence pages, Google Drive files), what is the chunking strategy for indexing into Milvus?

A) No chunking — index entire document as one vector
B) Fixed-size chunks of ~500 tokens with 50-token overlap
C) Paragraph-level chunking (split on double newline)
D) Section-level chunking (split on heading markers `#`, `##`)

[Answer]:C

---

**Q3**: When should re-indexing occur? (A signal or document already exists in Milvus)

A) Always upsert — overwrite existing vector with latest enrichment data
B) Skip if already indexed (index once, never update)
C) Re-index only if `updated_at` has changed since last index
D) Delete and re-insert (no upsert, force fresh insert)

[Answer]:B

---

**Q4**: What is the Milvus index type and metric to use for ANN search?

A) IVF_FLAT with L2 distance
B) HNSW with cosine similarity (IP)
C) IVF_SQ8 with L2 distance
D) Use Milvus default (auto-select)

[Answer]:D

---

**Q5**: The `KnowledgeIndexingService` (SVC-03) triggers indexing. When is it invoked?

A) Called by `EnrichmentService` after each enrichment run completes
B) Runs on its own schedule (APScheduler, separate from ingestion scheduler)
C) Called manually via an admin API endpoint
D) Both A and C (triggered by enrichment completion AND admin manual trigger)

[Answer]:D

---

### Section 2: Hybrid Search (HybridSearchEngine)

**Q6**: What is the BM25 keyword search implementation for PoC? (PostgreSQL full-text search vs. external library)

A) PostgreSQL `tsvector` / `ts_query` full-text search on `ingested_signals.raw_text`
B) Simple `ILIKE '%keyword%'` SQL search (no BM25 scoring)
C) In-process BM25 library (e.g., `rank_bm25`) against in-memory corpus
D) Skip BM25 for PoC — semantic search only

[Answer]:B

---

**Q7**: For Reciprocal Rank Fusion (RRF), what is the `k` constant to use?

A) k=60 (standard RRF default)
B) k=10 (aggressive re-ranking)
C) Simple score averaging (no RRF — just merge and sort by score)
D) Configurable via env var `RRF_K` (default 60)

[Answer]:A

---

**Q8**: What `SearchFilters` should `HybridSearchEngine.search()` support?

A) `source_name` only
B) `source_name`, `signal_type` (Bug/Enhancement/Support)
C) `source_name`, `signal_type`, `product_area`, `date_range`
D) No filters for PoC — full corpus search only

[Answer]:C

---

### Section 3: Citations (CitationEngine)

**Q9**: What is the citation inline marker format?

A) Numeric: `[1]`, `[2]`, `[3]` — matching Sources section
B) Source-type shorthand: `[JIRA-001]`, `[SF-002]`
C) Footnote style: superscript numbers only (no inline brackets)
D) No inline markers — only a Sources section at the end

[Answer]:A

---

**Q10**: What metadata is included per citation in the Sources section?

A) Source name + signal/document ID only
B) Source name + title/summary + date + URL/link (if available)
C) Source name + title + type (Signal vs Document) + date
D) Just source system name (e.g., "JIRA", "Salesforce", "Confluence")

[Answer]:A

---

**Q11**: How should `validate_citations()` handle a cited source that no longer exists in the database (deleted or purged)?

A) Remove the citation silently — don't show it
B) Show citation with `[Source unavailable]` label
C) Raise an error — treat missing citations as a system fault
D) Keep citation as-is (no validation for PoC)

[Answer]:C

---

### Section 4: Freshness Tracker

**Q12**: What is the staleness threshold? After how many hours without a refresh is a source considered "stale"?

A) 24 hours (1 day — matches daily ingestion schedule)
B) 48 hours
C) 72 hours
D) Configurable via env var `STALENESS_THRESHOLD_HOURS` (default 24)

[Answer]:A

---

**Q13**: What freshness label is shown to the user in Copilot responses?

A) Exact timestamp: "Data as of 2026-03-17 14:00 UTC"
B) Relative label: "Updated today", "Updated 2 days ago", "Stale (last updated 5 days ago)"
C) Simple flag: "Fresh" / "Stale"
D) No freshness label shown in query responses — admin dashboard only

[Answer]:A

---

**Q14**: Should `FreshnessTracker` record freshness per-source (e.g., "JIRA", "Salesforce") or per-run (individual ingestion run timestamps)?

A) Per-source — one row per source name, overwritten on each refresh
B) Per-run — append-only log (each run adds a new row)
C) Both — per-source summary table + per-run audit table

[Answer]:C

---

### Section 5: Error Handling & Edge Cases

**Q15**: If Milvus is unavailable during indexing, what should happen?

A) Fail fast — raise exception, mark `IndexingStatus` as FAILED
B) Retry 3 times with exponential backoff, then mark FAILED
C) Queue signals for later retry (in-memory queue, retry on next service start)
D) Log WARNING and skip — do not block the ingestion/enrichment pipeline

[Answer]:B

---

**Q16**: If `HybridSearchEngine.search()` receives a query with zero results from both semantic and keyword search, what should it return?

A) Empty list `[]` — caller handles empty result
B) Raise `NoResultsFoundError` — caller displays user-friendly message
C) Return a fallback set of recent signals (most recent 5 regardless of relevance)
D) Empty list with a `no_results_reason` metadata field

[Answer]:B
