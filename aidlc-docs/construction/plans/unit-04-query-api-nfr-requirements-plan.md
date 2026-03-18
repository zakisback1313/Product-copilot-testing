# NFR Requirements Plan — UNIT-04: Query API + LLM Integration

**Unit**: UNIT-04 Query API + LLM Integration
**Stage**: CONSTRUCTION — NFR Requirements
**Generated**: 2026-03-18
**Stories**: STR-014, STR-016, STR-017, STR-018, STR-019, STR-020, STR-021

---

## Execution Checklist

### Planning
- [x] Step 1: Analyze functional design artifacts
- [x] Step 2: Create NFR requirements plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (15 answers, no ambiguities; Q15=B noted as infra change)
- [x] Step 6: Resolve ambiguities — DONE (none detected)

### Generation (after answers)
- [x] Step 7: Generate `nfr-requirements.md` — DONE
- [x] Step 8: Generate `tech-stack-decisions.md` — DONE
- [x] Step 9: Update aidlc-state.md — DONE
- [x] Step 10: Present completion message — DONE
- [ ] Step 11: Wait for explicit approval

---

## Context Summary

UNIT-04 is the user-facing API layer: every user query enters here. It must:
- Handle LLM-based routing + synthesis (external API calls with ~10–30s latency)
- Serve up to 20 concurrent users (PoC pilot)
- Integrate with the knowledge service over HTTP (`http://knowledge:8001`)
- Apply security middleware (SECURITY-03/04/05/08/15)
- Run in Docker (local dev, PoC deployment)

Key NFR areas: response latency budget, LLM call timeout, retry strategy, request concurrency, error observability, and query input security.

---

## Questions

Please fill in each `[Answer]:` tag below.

---

### Section 1: Performance

---

**Question 1**
The end-to-end query latency budget is 30 seconds (from STR-014, STR-020). How should this budget be distributed across stages within the API?

A) No per-stage sub-budgets — enforce only the 30s overall timeout at the API response level; let individual calls (knowledge service, LLM) consume what they need
B) Explicit sub-budgets: knowledge retrieval ≤ 5s, LLM synthesis ≤ 20s, citation + freshness checks ≤ 3s, overhead ≤ 2s
C) Configurable via env vars: `SEARCH_TIMEOUT_SEC` (default 5), `LLM_TIMEOUT_SEC` (default 20)

[Answer]:A

---

**Question 2**
What HTTP timeout should be applied to calls from the API to the knowledge service (`http://knowledge:8001`)?

A) 5 seconds (fast fail — if knowledge is slow, return error quickly)
B) 10 seconds
C) Reuse the same env-var timeout pattern as UNIT-01/03 (`KNOWLEDGE_SERVICE_TIMEOUT_SEC`, default 10)

[Answer]:B

---

**Question 3**
Should the intent classification LLM call (routing) have the same timeout as the synthesis LLM call, or a shorter one?

A) Same timeout as synthesis (configured via `LLM_TIMEOUT_SEC`)
B) Separate shorter timeout for routing only — `LLM_ROUTING_TIMEOUT_SEC` (default 5s), since it's a simpler single-turn call
C) No explicit timeout for routing — rely on the overall 30s API timeout

[Answer]:A

---

### Section 2: Reliability and Retry

---

**Question 4**
If the knowledge service is temporarily unavailable (HTTP 503 / connection refused), should the API retry the search call before returning an error?

A) Yes — retry up to 2 times with 1s delay between attempts (fast retry for transient failures)
B) No — fail immediately and return the "Knowledge base temporarily unavailable" response
C) Yes — retry up to 3 times with exponential backoff (same pattern as UNIT-01 connectors)

[Answer]:A

---

**Question 5**
If the LLM synthesis call fails (timeout or API error), should the API retry?

A) Yes — retry once immediately (total 2 attempts)
B) Yes — retry up to 3 times with exponential backoff (same pattern as LLM Service used in Units 1–3)
C) No — fail immediately and return the "Unable to process your query" response (LLM timeouts are slow; retrying adds too much latency)

[Answer]:A

---

**Question 6**
What should happen to in-flight requests if the FastAPI container restarts (e.g., during a redeploy)?

A) Requests in flight are dropped; clients receive a connection reset. No special handling — acceptable for PoC.
B) Implement graceful shutdown: stop accepting new requests, wait up to 30s for in-flight requests to complete, then exit.

[Answer]:A

---

### Section 3: Concurrency and Scalability

---

**Question 7**
The PoC has ≤ 20 concurrent users. What Uvicorn worker configuration should be used?

A) Single process, single worker (simplest — fine for 20 users)
B) Single process, 2–4 async workers via `--workers 2` (slight headroom)
C) Single process with `--workers 1` but set `--limit-concurrency 50` to cap in-flight requests

[Answer]:A

---

**Question 8**
Should the API implement any request queuing or back-pressure if all Uvicorn workers are busy?

A) No — rely on default Uvicorn behaviour (connections queue in the OS TCP backlog)
B) Yes — add a semaphore limiting concurrent LLM synthesis calls to N (e.g., 5) to prevent LLM API rate-limit overload

[Answer]:A

---

### Section 4: Observability and Logging

---

**Question 9**
What log level should the API run at in development vs. production?

A) Dev = DEBUG, Prod = INFO (same pattern as UNIT-01)
B) Dev = DEBUG, Prod = WARNING (less verbose in production)
C) Always INFO (consistent across environments)

[Answer]:A

---

**Question 10**
Should query processing time (latency breakdown per stage) be logged for each request?

A) Yes — log timing for: intent classification, knowledge retrieval, LLM synthesis, citation validation, total (DEBUG level)
B) Yes — log total request duration only (INFO level via `StructuredLoggingMiddleware`)
C) No additional timing logging beyond what the middleware captures

[Answer]:A

---

**Question 11**
Should failed query attempts (LLM errors, knowledge service errors) trigger an alert?

A) Yes — log at ERROR level with structured fields; rely on log-based alerting (same as UNIT-01 `ALERT_WEBHOOK_URL` pattern)
B) No — ERROR logs are sufficient; no webhook alert for query failures (alerts only for ingestion failures per STR-027)
C) Yes — but only alert if error rate exceeds a threshold (e.g., 3 failures in 5 minutes)

[Answer]:C

---

### Section 5: Security

---

**Question 12**
The LLM synthesis prompt includes user-submitted query text. Should the query text be sanitized before being included in the prompt?

A) Yes — strip control characters and truncate to 500 chars (already validated by BR-Q01); no further sanitization needed
B) Yes — additionally escape any `{` `}` characters to prevent Jinja2 template injection in the prompt template rendering
C) Both A and B — strip control chars + escape template-special characters

[Answer]:A

---

**Question 13**
Should the `/admin/*` endpoints have any additional access protection beyond the global no-auth PoC policy?

A) No additional protection — same no-auth policy as all endpoints (PoC exception per Q4 in requirements)
B) Basic IP allowlist — restrict `/admin/*` to `127.0.0.1` or the internal Docker network CIDR only

[Answer]:A

---

### Section 6: Tech Stack Confirmation

---

**Question 14**
Which async HTTP client should be used for calls from UNIT-04 to the knowledge service?

A) `httpx` (async, modern, well-supported — already in requirements.txt from UNIT-03)
B) `aiohttp` (async, slightly lower overhead)
C) `requests` (sync — simpler but blocks the event loop)

[Answer]:A

---

**Question 15**
Should UNIT-04 run as a separate Docker container from the knowledge service (UNIT-03)?

A) Yes — separate `product-copilot-api` container on port 8000 (consistent with UNIT-03's standalone container pattern)
B) No — combine API and knowledge service into one container (simpler, but mixes concerns)

[Answer]:B

---
