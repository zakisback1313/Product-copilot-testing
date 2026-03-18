# Business Logic Model — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Overview

UNIT-03 contains four distinct business logic flows:
1. **Indexing Pipeline** — ingest enriched signals and documents into Milvus
2. **Hybrid Search** — retrieve semantically and lexically relevant content for a query
3. **Citation Building** — produce inline markers and a formatted Sources section
4. **Freshness Tracking** — record and expose data currency per source

---

## Flow 1: Indexing Pipeline (COMP-14 + SVC-03, STR-011)

### Trigger Conditions
- `KnowledgeIndexingService.index_for_source(source_name)` is called:
  - **Automatically**: by `EnrichmentService` after each successful enrichment run (Q5=D, BR-KNW-005)
  - **Manually**: via admin API `POST /admin/sources/{source_name}/reindex` (Q5=D, BR-KNW-005)

### Signal Indexing Flow

```
KnowledgeIndexingService.index_for_source(source_name)
  |
  +--> Query PostgreSQL: SELECT all RawSignal WHERE source_name = ? AND is_enriched = TRUE
  |
  +--> For each signal:
  |       |
  |       +--> Check IndexingStatus: already INDEXED? --> SKIP (BR-KNW-001)
  |       |
  |       +--> Build Milvus record:
  |       |       embedding = LLMService.get_embedding(signal.raw_text)
  |       |       metadata  = {signal_id, source_name, signal_type, product_area,
  |       |                    theme_cluster_id, sentiment_label, sentiment_score,
  |       |                    personas (JSON), topics (JSON), indexed_at} (BR-KNW-003)
  |       |
  |       +--> MilvusIndexer.upsert(collection="signals_index", record)
  |       |       [retry 3x exp backoff on MilvusException] (BR-KNW-015)
  |       |
  |       +--> Write IndexingStatus: status=INDEXED, milvus_pk=<assigned pk>
  |
  +--> Return IndexingResult(attempted, indexed, skipped, failed)
```

### Document Indexing Flow

```
KnowledgeIndexingService.index_documents_for_source(source_name)
  |
  +--> Query PostgreSQL: SELECT all RawDocument WHERE source_name = ?
  |
  +--> For each document:
  |       |
  |       +--> Check IndexingStatus: already INDEXED? --> SKIP (BR-KNW-001)
  |       |
  |       +--> Chunk document.raw_text on "\n\n" (paragraph split) (BR-KNW-002)
  |       |     Discard empty/whitespace chunks
  |       |
  |       +--> For each chunk (chunk_index, chunk_text):
  |       |       embedding = LLMService.get_embedding(chunk_text)
  |       |       MilvusIndexer.upsert(collection="documents_index",
  |       |                            {document_id, chunk_index, embedding,
  |       |                             source_name, chunk_text, indexed_at})
  |       |       [retry 3x exp backoff] (BR-KNW-015)
  |       |
  |       +--> Write IndexingStatus: status=INDEXED, milvus_pk=<first chunk pk>
  |
  +--> Return IndexingResult
```

### Milvus Failure Handling

```
On MilvusException during upsert:
  --> retry 1: wait 2s
  --> retry 2: wait 4s
  --> retry 3: wait 8s
  --> After 3 failures: write IndexingStatus(status=FAILED, error_message=sanitized),
                         increment attempt_count, log ERROR (BR-KNW-015)
  --> Do NOT raise — continue to next record (pipeline continues)
```

---

## Flow 2: Hybrid Search (COMP-12, STR-011)

### Entry Point

`HybridSearchEngine.search(query: str, filters: SearchFilters, top_k: int = 20)`

### Search Flow

```
search(query, filters, top_k=20)
  |
  +--> PARALLEL:
  |     |
  |     +--> Semantic Search:
  |     |     query_embedding = LLMService.get_embedding(query)
  |     |     milvus_results  = MilvusIndexer.search(query_embedding, filters, top_k)
  |     |     --> list[SearchResult] with semantic_score
  |     |
  |     +--> Keyword Search:
  |           Build ILIKE SQL: raw_text ILIKE '%<query>%'
  |           Apply filters (source_name, signal_type, product_area, date_range) (BR-KNW-008)
  |           Execute on ingested_signals + ingested_documents
  |           --> list[SearchResult] with keyword_rank (1-based position)
  |
  +--> fuse_results(semantic_results, keyword_results)
  |     --> Reciprocal Rank Fusion (k=60) (BR-KNW-007):
  |         For each result r with rank i in a list:
  |             rrf_score += 1 / (60 + i)
  |         Merge both lists, sum RRF scores for duplicates, sort descending
  |     --> Deduplicated, re-ranked list[SearchResult]
  |
  +--> If len(results) == 0: raise NoResultsFoundError (BR-KNW-016)
  |
  +--> Return top_k results sorted by rrf_score descending
```

### SearchFilters

Applied to both semantic (Milvus expr) and keyword (SQL WHERE):

| Filter | Semantic (Milvus expr) | Keyword (SQL WHERE) |
|---|---|---|
| `source_name` | `source_name == "{v}"` | `source_name = '{v}'` |
| `signal_type` | `signal_type == "{v}"` | `signal_type = '{v}'` |
| `product_area` | `product_area == "{v}"` | `product_area = '{v}'` (via JOIN) |
| `date_range` | `indexed_at >= {start_ms}` | `created_at >= '{start}'` |

Unset filters are omitted from both queries (no filter = full corpus).

---

## Flow 3: Citation Building (COMP-15, STR-013)

### Build Flow

`CitationEngine.build_citations(search_results: list[SearchResult]) -> CitationBundle`

```
build_citations(search_results)
  |
  +--> For each search_result (i = 1, 2, 3 ...):
  |     citation = Citation(
  |         marker    = f"[{i}]",
  |         source_name = result.source_name,
  |         record_id   = result.record_id,
  |         is_valid    = True  [tentative]
  |     )
  |
  +--> validate_citations([c.record_id for c in citations])
  |     For each record_id:
  |         EXISTS in ingested_signals or ingested_documents?
  |         --> No: raise CitationValidationError(f"Citation source {record_id} not found") (BR-KNW-011)
  |
  +--> format_sources_section(citations)
  |     Returns markdown:
  |       "**Sources**\n[1] JIRA | {record_id}\n[2] Salesforce | {record_id}\n..."
  |     (BR-KNW-010: source name + record ID only)
  |
  +--> Return CitationBundle(citations=citations, sources_section=formatted_text)
```

### Inline Marker Injection

The caller (UNIT-04 QueryOrchestrationService) is responsible for weaving `[1]`, `[2]` markers into the LLM synthesis response text. The `CitationEngine` produces only the ordered citation list and formatted Sources section.

---

## Flow 4: Freshness Tracking (COMP-16, STR-012)

### Record Refresh Flow

Called by `IngestionOrchestrationService` (UNIT-01) after each successful connector run:

```
FreshnessTracker.record_refresh(source_name, timestamp, record_count, triggered_by)
  |
  +--> UPSERT source_freshness:
  |     SET last_refreshed_at = timestamp,
  |         record_count      = record_count,
  |         is_stale          = FALSE
  |     WHERE source_name = source_name
  |     (INSERT if not exists)
  |
  +--> INSERT INTO freshness_runs:
  |     (id=uuid4(), source_name, refreshed_at=timestamp,
  |      record_count, triggered_by)
  |
  +--> Return void
```

### Staleness Check Flow

```
FreshnessTracker.is_stale(source_name, threshold_hours=24) -> bool
  |
  +--> SELECT last_refreshed_at FROM source_freshness WHERE source_name = ?
  +--> Return (now_utc - last_refreshed_at).total_seconds() > threshold_hours * 3600
  +--> (If source not found: return True — unknown source treated as stale)
```

### Freshness Status for Query Responses

```
FreshnessTracker.get_freshness(source_name) -> FreshnessStatus
  |
  +--> SELECT * FROM source_freshness WHERE source_name = ?
  +--> Compute is_stale (24h threshold)
  +--> Build display_label:
  |     f"Data as of {last_refreshed_at.strftime('%Y-%m-%d %H:%M')} UTC" (BR-KNW-013)
  +--> Return FreshnessStatus(source_name, last_refreshed_at, is_stale, display_label)
```

The freshness label is appended to Copilot responses by UNIT-04 using the sources retrieved from search results.

---

## Component Interaction Diagram

```
                    ┌─────────────────────────────────────────┐
                    │        KnowledgeIndexingService (SVC-03) │
                    │  - index_for_source()                    │
                    │  - index_documents_for_source()          │
                    └────────────┬────────────────────────────┘
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
     ┌────────▼───────┐  ┌───────▼───────┐  ┌──────▼───────┐
     │  MilvusIndexer │  │  LLMService   │  │ FreshnessTracker│
     │  (COMP-14)     │  │  (COMP-13)    │  │ (COMP-16)    │
     │  - upsert()    │  │  .get_embed() │  │ .record_refresh│
     │  - search()    │  └───────────────┘  └──────────────┘
     └────────────────┘
              │
    ┌─────────▼─────────────────────────┐
    │       HybridSearchEngine (COMP-12) │
    │  - search()                        │
    │  - semantic_search()               │
    │  - keyword_search() [ILIKE SQL]    │
    │  - fuse_results() [RRF k=60]       │
    └──────────┬─────────────────────────┘
               │
    ┌──────────▼──────────┐
    │  CitationEngine      │
    │  (COMP-15)           │
    │  - build_citations() │
    │  - validate()        │
    │  - format_sources()  │
    └─────────────────────┘
```
