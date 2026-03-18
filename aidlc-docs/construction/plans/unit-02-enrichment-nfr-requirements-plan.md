# NFR Requirements Plan — UNIT-02: Enrichment Pipeline

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: LLM Call Performance & Timeouts

## Question 1
Each signal makes up to 5 sequential LLM API calls (classify → product map → theme embed → persona extract → sentiment). What timeout should apply to each individual LLM API call?

A) **5 seconds** — aggressive; fast-fail to avoid stalling the pipeline
B) **15 seconds** — moderate; enough for typical LLM completion latency
C) **30 seconds** — generous; handles slow responses without failing prematurely
D) **Configurable via env var** — `LLM_REQUEST_TIMEOUT_SECONDS`, default 30
E) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 2: LLM Retry Strategy

## Question 2
If an LLM API call fails transiently (e.g., HTTP 429 rate limit or 5xx server error), should the enrichment service retry?

A) **No retry** — fail the step immediately; log and continue to the next enrichment step
B) **Retry up to 2 times** — exponential backoff (e.g., 2s, 4s) per step before marking it failed
C) **Retry up to 3 times** — same as above but more attempts; aligns with UNIT-01 retry pattern
D) **Configurable via env var** — `LLM_MAX_RETRIES`, default 2
E) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 3: Enrichment Throughput / Rate Limiting

## Question 3
The enrichment pipeline processes 1 signal at a time with up to 5 LLM calls per signal. Should any rate limiting or delay be applied between signals or between LLM calls to avoid overwhelming the Truefoundry API?

A) **No throttling** — send calls as fast as the LLM responds; rely on Truefoundry's own rate limiting (HTTP 429 triggers retry)
B) **Configurable inter-signal delay** — `ENRICHMENT_SIGNAL_DELAY_SECONDS` env var (float, default 0.0); allows slow-down if needed
C) **Configurable inter-call delay** — `ENRICHMENT_LLM_CALL_DELAY_SECONDS` env var (float, default 0.0); delay between each LLM step within a signal
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 4: Embedding Model Availability / Fallback

## Question 4
Theme clustering requires `get_embedding()` from the LLM service. If the embedding endpoint is unavailable (e.g., model not deployed), the theme clustering step fails per BR-ENC-018. Should there be a fallback strategy for the entire enrichment run?

A) **No fallback** — embedding failures are caught per-step (BR-ENC-008); signals proceed without theme clustering. Accept PARTIAL enrichment.
B) **Skip theme clustering for the entire run if first embedding call fails** — avoid repeated failed calls for every signal in that run; log once at WARNING
C) **Environment variable circuit breaker** — `THEME_CLUSTERING_ENABLED` flag (default `true`); if `false`, skip theme clustering entirely without calling the LLM
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 5: Logging Level & Verbosity

## Question 5
What logging behavior should the enrichment service use? (Reusing the same `SensitiveDataFilter` from UNIT-01 is mandatory per BR-ENC-025.)

A) **Same as UNIT-01** — `LOG_LEVEL` env var (default `INFO` in prod, `DEBUG` in dev); `SensitiveDataFilter` applied; stdout only
B) **Per-signal DEBUG logs** — log each enrichment step result at DEBUG level, including truncated LLM responses (for observability); INFO for run-level summaries
C) **Minimal logging** — only log enrichment run start/end at INFO and failures at WARNING; no per-step logging
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 6: Enrichment Run Concurrency Guard

## Question 6
`EnrichmentService.enrich_signals()` may be called multiple times quickly (e.g., 3 connector runs complete in rapid succession). Should there be a guard against concurrent enrichment runs?

A) **No guard** — allow concurrent enrichment runs; each processes its own signal_ids independently; PostgreSQL handles concurrent writes at row level
B) **PostgreSQL advisory lock** — reuse the same advisory lock pattern from UNIT-01; only one enrichment run at a time; subsequent calls wait or skip
C) **In-process flag** — a simple `threading.Lock()` or `asyncio.Lock()` in-process flag; prevents concurrent runs within the same process only
D) **Queue-based deduplication** — deduplicate signal_ids before starting; if a signal is already being enriched, skip it in the new run
E) Other (please describe after [Answer]: tag below)

[Answer]:A
---

## Section 7: Database Write Error Handling

## Question 7
Each enrichment step writes to its own table immediately after completion (BR-ENC-007). If a DB write fails (e.g., connection lost, constraint violation), how should it be handled?

A) **Fail the step** — treat a DB write failure the same as an LLM failure; log WARNING, add to `failed_steps`, continue to next enrichment step
B) **Retry the DB write** — retry up to 2 times with brief backoff before failing the step; handles transient connection issues
C) **Fail the entire signal** — if any DB write fails, skip remaining steps for that signal; still mark `is_enriched=True` with FAILED status
D) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 8: LLM Prompt File Loading

## Question 8
The enrichment components load prompt templates from files (e.g., `classify.txt`, `map_product.txt`, `sentiment.txt`). How should prompts be loaded?

A) **Load from disk on each call** — read the prompt file every time `classify()`, `map()`, etc. is called; always picks up file changes without restart
B) **Load once at service startup, cache in memory** — read all prompt files when the enrichment service initializes; restart required to pick up changes
C) **Embedded as string constants in the component** — no separate prompt files; prompts are Python string literals in each component file
D) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 9: Alerting on Enrichment Failures

## Question 9
If an `EnrichmentRun` completes with `overall_status=FAILED` (all signals failed) or a high failure rate (e.g., >50% PARTIAL), should an alert be sent?

A) **No alerting** — rely on log monitoring; operators check logs for enrichment failures
B) **Reuse UNIT-01 `AlertWebhookService`** — send a webhook alert to `ALERT_WEBHOOK_URL` on `FAILED` run status; best-effort, never blocks enrichment
C) **Alert only on complete FAILED runs** — webhook alert only when `EnrichmentRun.status=FAILED`; PARTIAL runs log WARNING but don't alert
D) **Configurable threshold alert** — alert when failed percentage exceeds `ENRICHMENT_FAILURE_ALERT_THRESHOLD` (default 1.0 = 100%, i.e., all failed)
E) Other (please describe after [Answer]: tag below)

[Answer]:C

---

## NFR Requirements Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze UNIT-02 functional design artifacts
- [x] Step 2: Create NFR Requirements plan (this document)
- [x] Step 3: Generate context-appropriate questions (9 questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-02-enrichment/nfr-requirements/nfr-requirements.md`
- [x] Step 6b: Generate `aidlc-docs/construction/unit-02-enrichment/nfr-requirements/tech-stack-decisions.md`
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval — APPROVED (2026-03-18)
- [x] Step 9: Mark NFR Requirements UNIT-02 complete in aidlc-state.md
