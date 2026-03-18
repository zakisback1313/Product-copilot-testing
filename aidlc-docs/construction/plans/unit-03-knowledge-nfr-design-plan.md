# NFR Design Plan — UNIT-03: Knowledge Layer

**Phase**: CONSTRUCTION — NFR Design
**Unit Directory**: `knowledge/`

---

## Context

Most UNIT-03 NFR design decisions are already well-defined by the requirements. Only 3 targeted questions are needed to resolve implementation pattern choices.

---

## Design Steps

- [x] Step 1 — Define resilience patterns (Milvus retry, embedding retry, per-record isolation)
- [x] Step 2 — Define performance patterns (sequential indexing, search timing)
- [x] Step 3 — Define observability patterns (logging, alerting)
- [x] Step 4 — Define logical components (MilvusIndexer, KnowledgeIndexingService wiring)

---

## Questions

Please answer all `[Answer]:` tags below, then respond "done".

---

**Q1**: Where should `pymilvus connections.connect()` be called?

A) In `MilvusIndexer.__init__()` — connection established when indexer is instantiated
B) Once at application startup (e.g., `knowledge/__init__.py` or `indexing_service.py` module level) — shared across all components

[Answer]:B

---

**Q2**: Should `KnowledgeIndexingService` use a **single DB session** for the entire indexing run (writing all `IndexingStatus` rows in one transaction), or **one session per record**?

A) One session per record — open, write `IndexingStatus`, commit, close (consistent with how UNIT-01 connectors write per-batch)
B) Single session for the run — flush after each record, commit once at the end (consistent with UNIT-02 single-session-per-signal pattern)

[Answer]:A

---

**Q3**: Should `FreshnessTracker.record_refresh()` be called by `KnowledgeIndexingService` after indexing, or does it remain the responsibility of `IngestionOrchestrationService` (UNIT-01) exclusively?

A) UNIT-01 only — `IngestionOrchestrationService` calls `FreshnessTracker` after each connector run; UNIT-03 does not update freshness
B) Both — UNIT-01 calls it after ingestion; UNIT-03 also updates it after a manual re-index run
C) UNIT-03 only — move freshness tracking responsibility entirely to the Knowledge Layer

[Answer]:A
