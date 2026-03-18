# NFR Design Plan — UNIT-04: Query API + LLM Integration

**Unit**: UNIT-04 Query API + LLM Integration
**Stage**: CONSTRUCTION — NFR Design
**Generated**: 2026-03-18

---

## Execution Checklist

### Planning
- [x] Step 1: Analyze NFR requirements
- [x] Step 2: Create NFR design plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=A tenacity, Q2=A QueryOrchestrationService)
- [x] Step 6: Resolve ambiguities — DONE (none)

### Generation (after answers)
- [x] Step 7: Generate `nfr-design-patterns.md` — DONE (10 patterns)
- [x] Step 8: Generate `logical-components.md` — DONE (9 components)
- [x] Step 9: Update aidlc-state.md — DONE
- [x] Step 10: Present completion message — DONE
- [ ] Step 11: Wait for explicit approval

---

## Context

Most NFR design decisions for UNIT-04 follow directly from established patterns in UNIT-01/02/03 (tenacity retries, `time.perf_counter()` timing, `sanitize_error()`, `get_logger()`). Only two decisions have genuine ambiguity requiring input.

---

## Questions

Please fill in each `[Answer]:` tag below.

---

**Question 1**
How should the retry patterns (knowledge module: 2×/1s delay; LLM: 1 immediate retry) be implemented?

A) **`tenacity` library** — `@retry` decorator with `stop_after_attempt` + `wait_fixed` / `wait_none`. Consistent with UNIT-03 pattern (DP-KNW-03). Clean, testable.
B) **Manual async try/except loop** — explicit `for attempt in range(N)` loop with `await asyncio.sleep(delay)`. More verbose but no extra dependency.

[Answer]: A

---

**Question 2**
Where should the in-memory rolling error rate counter (NFR-R04: 3 failures in 5 min → webhook alert) live?

A) **`QueryOrchestrationService`** — the counter is updated each time the service catches an LLM or knowledge module error. Keeps alerting logic close to where failures occur.
B) **`StructuredLoggingMiddleware`** — the middleware intercepts all HTTP 5xx-equivalent outcomes (any query that resulted in an error response) and maintains the counter as a cross-cutting concern.

[Answer]: A

---
