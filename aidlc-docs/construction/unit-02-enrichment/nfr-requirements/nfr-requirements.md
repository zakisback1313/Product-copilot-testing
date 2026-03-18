# NFR Requirements — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Performance Requirements

### NFR-ENC-PERF-01: LLM Call Timeout
Each individual LLM API call (completion or embedding) must time out after **15 seconds** (Q1=B).
This applies to all 5 enrichment step LLM calls: classify, product map, embed, persona extract, sentiment.
Timeout is a hard constant — not configurable via env var for PoC.
If a call times out, it counts as an exception and is handled per BR-ENC-008 (step marked failed, pipeline continues).

### NFR-ENC-PERF-02: No Enrichment Throughput Throttle
No inter-signal delay or inter-LLM-call delay is applied (Q3=A).
Signals are processed as fast as LLM responses arrive.
HTTP 429 responses from Truefoundry are handled by the LLM retry logic (NFR-ENC-REL-01), not by proactive throttling.

---

## Reliability Requirements

### NFR-ENC-REL-01: LLM Retry on Transient Failures
Each LLM API call is retried up to **2 times** on transient failures (Q2=B):
- **Trigger conditions**: HTTP 5xx responses, HTTP 429 (rate limit), `requests.Timeout`, `requests.ConnectionError`
- **Backoff**: exponential — wait 2s after 1st failure, 4s after 2nd failure
- **Scope**: per-step; retries apply independently to each of the 5 enrichment steps
- **On exhaustion**: the step is marked failed in `EnrichmentStatus.failed_steps`; pipeline continues to the next step

### NFR-ENC-REL-02: DB Write Retry on Transient Failures
Each per-step DB write (to `signal_classifications`, `signal_product_mappings`, etc.) is retried up to **2 times** on transient errors (Q7=B):
- **Trigger conditions**: `sqlalchemy.exc.OperationalError` (connection issues), `sqlalchemy.exc.DisconnectionError`
- **Backoff**: 1s wait between retries
- **On exhaustion**: treat as a step failure — log WARNING, add to `failed_steps`, continue to next enrichment step (consistent with BR-ENC-008)
- **Note**: Constraint violations (`IntegrityError`) are NOT retried — they indicate a logic error and are logged at ERROR

### NFR-ENC-REL-03: No Concurrency Guard
No advisory lock or in-process lock is applied to `EnrichmentService.enrich_signals()` (Q6=A).
Each call processes its own `signal_ids` list independently.
PostgreSQL handles concurrent writes at the row level (unique key on `signal_id` per enrichment table).
`is_enriched=True` on `RawSignal` (set at end of processing) prevents re-processing of the same signal across concurrent runs (BR-ENC-006).

### NFR-ENC-REL-04: No Theme Clustering Fallback
If `get_embedding()` fails for a signal, theme clustering is skipped for that signal only per BR-ENC-018 (Q4=A).
No run-level circuit breaker is applied.
Repeated embedding failures across many signals result in multiple PARTIAL statuses — acceptable for PoC.

---

## Observability Requirements

### NFR-ENC-OBS-01: Log Level
Logging follows the same pattern as UNIT-01 (Q5=A):
- `LOG_LEVEL` env var controls level (default `INFO`; `DEBUG` for local dev)
- **INFO**: enrichment run start, enrichment run end (with summary counts), cluster label job completion
- **WARNING**: per-step LLM failure, DB write failure, theme clustering skip
- **ERROR**: unexpected unhandled exceptions at run level
- **DEBUG**: per-step result details (classification label, product area, sentiment score, etc.)

### NFR-ENC-OBS-02: Sensitive Data Redaction
`SensitiveDataFilter` from `ingestion.logging_config` is reused for all enrichment log output (BR-ENC-025).
`TRUEFOUNDRY_API_KEY`, `TRUEFOUNDRY_BASE_URL`, and `raw_text` content are never logged in full.
`raw_llm_response` fields in DB are truncated to 500 chars (domain entity spec).

### NFR-ENC-OBS-03: Log Output
Stdout only; no file logging (consistent with UNIT-01, PoC scope).

---

## Alerting Requirements

### NFR-ENC-ALERT-01: Webhook Alert on Complete Run Failure
Reuse `AlertWebhookService` from `ingestion.alert` to send a best-effort webhook alert when `EnrichmentRun.status=FAILED` (all signals failed) (Q9=C).
- **Trigger**: `EnrichmentRun.status=FAILED` only (PARTIAL runs log WARNING but do not alert)
- **Destination**: `ALERT_WEBHOOK_URL` env var (shared with ingestion alerts)
- **Behavior**: best-effort POST; never raises or blocks enrichment completion; 5s timeout

---

## Maintainability Requirements

### NFR-ENC-MAINT-01: Prompt File Loading
All LLM prompt templates are loaded **once at enrichment service startup** and cached in memory (Q8=B).
- Prompts are loaded from `enrichment/prompts/` directory
- Files: `classify.txt`, `map_product.txt`, `label_cluster.txt`, `extract_personas.txt`, `sentiment.txt`
- If any prompt file is missing at startup, the service raises `ConfigurationError` and does not start
- To pick up prompt changes, restart the container

---

## Security Compliance

| Security Rule | Requirement | Status |
|---|---|---|
| SECURITY-12 (BR-ENC-024) | `TRUEFOUNDRY_API_KEY`, `TRUEFOUNDRY_BASE_URL`, `PRODUCT_AREAS` from env vars only | Enforced — no hardcoding |
| SECURITY-03 (BR-ENC-025) | `SensitiveDataFilter` applied to all enrichment log output | Enforced — reuse from `ingestion.logging_config` |
| SECURITY-15 (BR-ENC-026) | All LLM API calls wrapped in explicit exception handling; no unhandled exceptions | Enforced — per-step try/except in `_enrich_single_signal()` |
| SECURITY-08 | No authentication (PoC exception — internal only) | N/A — enrichment has no external-facing API |
