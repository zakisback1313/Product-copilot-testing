# NFR Design Plan — UNIT-01: Data Ingestion Service

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Retry Pattern Granularity

## Question 1
NFR-REL-02 requires 3-retry exponential backoff for all connectors on HTTP 5xx / connection errors. At what level should the `tenacity` retry decorator be applied?

A) **Per HTTP request** — retry wraps individual API calls (`_get()`, `_post()`). If a paginated fetch fails mid-way (e.g., error on page 5 of 10), only that page request is retried from the current page.
B) **Per connector fetch method** — retry wraps the entire `fetch_jsd_tickets()` / `fetch_closed_lost_opportunities()` etc. If a fetch fails mid-pagination, the whole fetch restarts from the beginning (simpler but re-fetches already-processed pages).
C) **Both** — retry at per-request level for most connectors; per-fetch-method for KLAS (stateful scraping session makes per-request retry cleaner to reason about)
D) Other (please describe after [Answer]: tag below)

[Answer]:C

---

## Section 2: Advisory Lock Connection Strategy

## Question 2
NFR-SCHED-01 requires holding a PostgreSQL advisory lock for the duration of the pipeline run. How should the connection holding the lock be managed?

A) **Dedicated lock connection** — open a separate DB connection exclusively for the advisory lock at pipeline start; hold it open until `run_all()` completes; close it after. Uses one extra connection slot (pool=2 so 3 total while running).
B) **Reuse pool connection** — acquire the advisory lock on a connection checked out from the pool; pass it explicitly to `run_all()` so the same connection is used throughout the pipeline run. Avoids the extra connection slot.
C) **Session-scoped on main orchestrator session** — the IngestionOrchestrationService opens one SQLAlchemy session for the whole pipeline run, acquires the lock on it, and all DB writes happen within that session. The lock releases when the session closes.
D) Other (please describe after [Answer]: tag below)

[Answer]:   B

---

## NFR Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze NFR requirements artifacts (nfr-requirements.md, tech-stack-decisions.md)
- [x] Step 2: Create NFR design plan (this document)
- [x] Step 3: Generate context-appropriate questions (2 targeted questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-01-ingestion/nfr-design/nfr-design-patterns.md` — DONE
- [x] Step 6b: Generate `aidlc-docs/construction/unit-01-ingestion/nfr-design/logical-components.md` — DONE
- [ ] Step 7: Present completion message — IN PROGRESS
- [ ] Step 8: Wait for explicit approval
- [ ] Step 9: Mark NFR Design UNIT-01 complete in aidlc-state.md
