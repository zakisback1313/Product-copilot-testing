# NFR Requirements Plan — UNIT-01: Data Ingestion Service

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Performance Requirements

## Question 1
What is the acceptable maximum wall-clock time for a full scheduled ingestion run (all 5 connectors combined)?

A) 5 minutes — tight budget, suitable for near-real-time freshness
B) 15 minutes — moderate budget, covers most API-rate-limited scenarios
C) 30 minutes — relaxed budget, allows for retries and large data volumes
D) No hard limit — runs as long as it takes; just log total duration
E) Other (please describe after [Answer]: tag below)

[Answer]:D

---

## Question 2
What is the acceptable maximum time per individual connector run (e.g., JIRA, Salesforce, KLAS each individually)?

A) 2 minutes per connector
B) 5 minutes per connector
C) 10 minutes per connector
D) No per-connector limit — only the overall pipeline limit (from Q1) applies
E) Other (please describe after [Answer]: tag below)

[Answer]:D

---

## Section 2: Reliability & Retry Configuration

## Question 3
Should connector HTTP timeouts (connect + read) be configurable via environment variables, or hardcoded defaults?

A) Hardcoded defaults only — connect=10s, read=30s (simple for PoC)
B) Environment-variable overrides with defaults — `CONNECTOR_CONNECT_TIMEOUT` / `CONNECTOR_READ_TIMEOUT` (flexible)
C) Per-connector env vars — e.g., `JIRA_READ_TIMEOUT`, `SF_READ_TIMEOUT` (maximum flexibility)
D) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Question 4
The functional design specifies 3 retries with exponential backoff for JIRA (HTTP 429) and 1 retry for Salesforce token refresh (HTTP 401). Should this retry behavior be extended to ALL connectors for transient errors (HTTP 5xx, connection reset)?

A) Yes — apply 3-retry exponential backoff to all connectors for HTTP 5xx and connection errors
B) No — keep connector-specific retry rules as designed; no blanket retry for all connectors
C) Yes for HTTP 5xx only — retry all connectors on server errors, but not connection resets
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 3: Observability & Logging

## Question 5
What is the target log level for the ingestion service in local development and in production?

A) Development: DEBUG — Production: INFO
B) Development: DEBUG — Production: WARNING (fewer logs in prod)
C) Development: INFO — Production: INFO (same level both environments)
D) Configurable via `LOG_LEVEL` env var with default INFO for both
E) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Question 6
Where should ingestion service logs be written?

A) stdout only — suitable for Docker/K8s log collection (12-factor app style)
B) stdout + rotating file (`logs/ingestion.log`, max 50 MB, 5 rotations)
C) stdout only for PoC; file logging deferred to production setup
D) Other (please describe after [Answer]: tag below)

[Answer]:C

---

## Question 7
Should the ingestion service emit structured logs (JSON format) or plain text logs?

A) Plain text — human-readable, easier to grep in PoC
B) Structured JSON — machine-parseable, better for future log aggregation (e.g., Elastic, Splunk)
C) Configurable via `LOG_FORMAT` env var with default plain text
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 4: Alerting & Staleness Notifications

## Question 8
When a data source transitions to `STALE` status (last successful run > 24 hours ago or connector `FAILED`), should the system actively notify anyone?

A) No notification — staleness is visible in the Admin Dashboard only (query SourceFreshness)
B) Log a WARNING level message — surfaced in logs but no push notification
C) Write a stale alert record to a DB table — admin dashboard polls and displays a banner
D) Send an email or Slack notification to a configured webhook (requires `ALERT_WEBHOOK_URL` env var)
E) Other (please describe after [Answer]: tag below)

[Answer]:D

---

## Section 5: Database & Connection Management

## Question 9
What PostgreSQL connection pool configuration should the ingestion service use?

A) Minimal — pool size 2, max overflow 5 (PoC: low concurrency, few connectors)
B) Standard — pool size 5, max overflow 10, pool timeout 30s
C) Configurable via env vars — `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` with defaults of 5/10
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 6: Scheduler & Concurrency

## Question 10
The scheduler uses APScheduler `BackgroundScheduler`. Should the ingestion job be protected by a distributed lock (e.g., a DB row lock) to prevent duplicate runs if the service is accidentally started twice?

A) Yes — use a PostgreSQL advisory lock or a `scheduler_lock` DB table to prevent concurrent runs
B) No — for PoC, rely on process-level single instance (only one ingestion service process runs at a time); no distributed lock needed
C) Yes — use an `IngestionRun` status check (already in BR-025) as the concurrency guard; no separate lock table needed
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 7: KLAS Web Scraping NFRs

## Question 11
For KLAS web scraping, should a delay be introduced between page requests to reduce load on the KLAS server?

A) No delay — scrape as fast as possible (PoC; KLAS is internal/low-traffic)
B) Fixed delay — 1 second between page requests
C) Configurable delay via `KLAS_REQUEST_DELAY_SECONDS` env var with default 1s
D) Adaptive delay — respect any `Retry-After` header if the server rate-limits; otherwise no delay
E) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 8: Data Retention

## Question 12
The requirements specify indefinite retention of ingested records (Q11=A from requirements). Should there be any housekeeping for `IngestionRun` records (the audit trail of every connector run)?

A) No — retain all IngestionRun records indefinitely (consistent with requirements)
B) Retain last 90 days of IngestionRun records; older runs are deleted by a cleanup job
C) Retain last 30 days; purge older runs
D) Configurable retention — `INGESTION_RUN_RETENTION_DAYS` env var, default 90
E) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## NFR Requirements Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze functional design artifacts (domain-entities.md, business-logic-model.md, business-rules.md)
- [x] Step 2: Create NFR requirements plan (this document)
- [x] Step 3: Generate context-appropriate questions (12 questions across 8 categories)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-01-ingestion/nfr-requirements/nfr-requirements.md` — DONE
- [x] Step 6b: Generate `aidlc-docs/construction/unit-01-ingestion/nfr-requirements/tech-stack-decisions.md` — DONE
- [ ] Step 7: Present completion message — IN PROGRESS
- [ ] Step 8: Wait for explicit approval
- [ ] Step 9: Mark NFR Requirements UNIT-01 complete in aidlc-state.md
