# NFR Requirements Plan — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — NFR Requirements
**Unit Directory**: `knowledge/`
**Stories**: STR-011, STR-012, STR-013

---

## Unit Context (from Functional Design)

- **Indexing**: MilvusIndexer + LLMService (embedding generation), skip-if-indexed, 3-retry on Milvus failure
- **Search**: Hybrid ILIKE + ANN → RRF k=60, `NoResultsFoundError` on empty
- **Citations**: Numeric markers, validate existence, `CitationValidationError` on missing
- **Freshness**: Dual-write (source summary + run audit), 24h staleness, exact UTC timestamp label
- **External deps**: Milvus (pymilvus), LLMService COMP-13 (shared), PostgreSQL

---

## NFR Assessment Questions

Please answer all `[Answer]:` tags below, then respond "done".

---

### Section 1: Performance

**Q1**: What is the maximum allowed latency for `HybridSearchEngine.search()` end-to-end (embedding call + Milvus ANN + ILIKE SQL + RRF)?

A) 5 seconds — acceptable for PoC search latency
B) 10 seconds
C) Same as overall query latency budget (30s) — search is just one step; no separate limit
D) No limit set — measure and iterate post-PoC

[Answer]:C

---

**Q2**: What is the allowed timeout for a single LLM embedding call (`LLMService.get_embedding()`) during indexing?

A) Reuse the same 15s timeout already set in `LLMService` (UNIT-02)
B) A separate, longer timeout (e.g., 30s) for batch indexing context
C) No timeout — embedding calls block until response

[Answer]:A

---

**Q3**: Should `KnowledgeIndexingService` process signals/documents sequentially or in batches?

A) Sequential (one at a time) — simple for PoC
B) Batches of 10 — call `LLMService.get_embedding()` once per batch (if the API supports batch embedding)
C) Batches of 50
D) No preference — Truefoundry API is single-text only; sequential is the only option

[Answer]:A

---

### Section 2: Reliability / Observability

**Q4**: What log events should `KnowledgeIndexingService` emit?

A) Run-level only: indexing started, indexing complete (with counts: attempted/indexed/skipped/failed)
B) Run-level + per-record WARNING on failure (same pattern as UNIT-01/02)
C) Run-level + per-record DEBUG for every indexed record (verbose)

[Answer]:A

---

**Q5**: Should a webhook alert fire when an indexing run completes with failures?

A) Yes — reuse `AlertWebhookService` from `ingestion.alert` on any FAILED records (consistent with UNIT-01/02)
B) No — indexing failures are logged only; no alerting for PoC
C) Yes, but only if ALL records in the run failed (total failure only)

[Answer]:A

---

**Q6**: Should `HybridSearchEngine.search()` emit any performance metrics or log timing?

A) Yes — log elapsed time at DEBUG level for semantic search, keyword search, and RRF steps separately
B) Yes — log total search latency at INFO level only
C) No — no search timing logs for PoC

[Answer]:A

---

### Section 3: Tech Stack

**Q7**: Which `pymilvus` version / connection approach should be used for Milvus?

A) `pymilvus` default (latest stable) — `connections.connect(host, port)` with `Collection` API
B) `pymilvus` MilvusClient (newer SDK) — `MilvusClient(uri=...)`
C) No preference — use whatever works with Milvus standalone Docker

[Answer]:A

---

**Q8**: Should Milvus connection parameters be configurable via env vars?

A) Yes — `MILVUS_HOST` (default `localhost`) and `MILVUS_PORT` (default `19530`)
B) Hardcoded `localhost:19530` — PoC local only, no need for env vars
C) Single `MILVUS_URI` env var (e.g., `tcp://localhost:19530`)

[Answer]:A

---

**Q9**: Should `IndexingStatus` writes use the same DB session/engine as UNIT-01/02 (shared `db/base.py`) or a separate connection?

A) Shared — reuse `engine` from `db/base.py` (consistent with all other units)
B) Separate connection — knowledge layer should have its own DB session factory
C) No preference

[Answer]:A
