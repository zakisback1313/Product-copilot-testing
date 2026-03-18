# NFR Requirements — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## 1. Performance Requirements

### NFR-PERF-01: Pipeline Run Duration
- **Requirement**: No hard wall-clock limit on the full scheduled ingestion pipeline run.
- **Rationale**: Connectors run sequentially; total duration is unpredictable due to variable API load, data volume, and retry delays. Imposing a hard cutoff would abort partially-successful runs and leave data in an inconsistent freshness state.
- **Implementation**: At job start, record `run_start_time`. At job end, log `INFO "Pipeline complete. Total duration: {elapsed}s"`. If duration exceeds 3600s (1 hour), log `WARNING "Pipeline run exceeded 1h — consider reviewing connector performance"`. No termination.
- **Env Variable**: `INGESTION_SLOW_RUN_WARN_SECONDS` (default: 3600)

### NFR-PERF-02: Per-Connector Duration
- **Requirement**: No hard time limit per individual connector run.
- **Rationale**: Consistent with NFR-PERF-01; per-connector budgets would require complex partial-abort logic not warranted for PoC. HTTP read timeout (NFR-REL-01) provides the only time-bound at the request level.
- **Implementation**: Log connector start and end time at `INFO` level. Warn if a single connector exceeds `CONNECTOR_SLOW_RUN_WARN_SECONDS` (default: 600s / 10 min).

---

## 2. Reliability Requirements

### NFR-REL-01: HTTP Timeout Configuration
- **Requirement**: All connector HTTP calls use configurable timeouts via environment variables with sensible defaults.
- **Connect Timeout**: `CONNECTOR_CONNECT_TIMEOUT` — default **10 seconds**
- **Read Timeout**: `CONNECTOR_READ_TIMEOUT` — default **30 seconds**
- **Implementation**: Pass `timeout=(CONNECTOR_CONNECT_TIMEOUT, CONNECTOR_READ_TIMEOUT)` to all `requests.get()` / `requests.post()` calls. Both variables are read once at connector initialization.
- **Security Note (BR-029)**: Timeout values from env vars are validated to be positive integers before use.

### NFR-REL-02: Universal Retry Policy
- **Requirement**: All connectors apply 3-retry exponential backoff for transient errors: HTTP 5xx responses AND connection-level errors (connection reset, timeout, DNS failure).
- **Retry Policy**:
  - Max attempts: **3** (plus the initial attempt = 4 total)
  - Backoff: `min(2^attempt, 32)` seconds (capped at 32s)
  - Retry triggers: HTTP 500, 502, 503, 504; `requests.exceptions.ConnectionError`; `requests.exceptions.Timeout`
  - Do NOT retry: HTTP 4xx (except JIRA 429 — already covered), HTTP 401 Salesforce token refresh (1 retry, handled separately)
- **Implementation**: Use `tenacity` library with `retry_if_exception_type` + `wait_exponential` + `stop_after_attempt(3)`. On all retries exhausted, raise `ConnectorError(stage='fetch')`.
- **Supersedes**: BR-011 (JIRA-specific) is now generalized to all connectors. BR-013 (Salesforce 401 retry) remains a separate 1-retry token-refresh path.

---

## 3. Observability Requirements

### NFR-OBS-01: Log Levels
- **Development**: `DEBUG` — includes full request/response metadata (excluding credentials), pagination counters, per-record processing steps.
- **Production**: `INFO` — connector start/stop, record counts, run status, WARNING/ERROR for failures.
- **Implementation**: Set via `LOG_LEVEL` env var. Application reads `os.environ.get('LOG_LEVEL', 'INFO')`. When running locally without `LOG_LEVEL` set, default to `INFO`; developers explicitly set `LOG_LEVEL=DEBUG` in their `.env`.
- **Security Note (BR-030)**: At DEBUG level, request URLs are logged but headers (Authorization) and body values sourced from secrets are redacted.

### NFR-OBS-02: Log Destination
- **Requirement**: stdout only for PoC. File-based log rotation is deferred to production deployment setup.
- **Rationale**: Docker/K8s collects stdout logs via log drivers. Adding file logging introduces path management and rotation configuration complexity not needed for PoC.
- **Implementation**: `logging.StreamHandler(sys.stdout)` only. No `FileHandler`.

### NFR-OBS-03: Log Format
- **Requirement**: Plain text format — human-readable, easy to `grep` during PoC development.
- **Format**: `%(asctime)s [%(levelname)s] %(name)s — %(message)s`
- **Example**: `2026-03-18 02:00:01,234 [INFO] ingestion.jira — JSD: fetched 47 records since 2026-03-17T02:00:00Z`
- **Future Note**: JSON structured logging can be enabled by swapping the formatter — no logic changes required.

---

## 4. Alerting Requirements

### NFR-ALERT-01: Staleness Webhook Notification
- **Requirement**: When a source transitions to `STALE`, the system sends a push notification to a configured webhook URL (Slack incoming webhook or email service).
- **Trigger**: Source status becomes `STALE` (BR-020: `last_successful_run_at` > 24 hours ago OR run status = `FAILED`).
- **Implementation**:
  - `ALERT_WEBHOOK_URL` env var — if set, POST a JSON payload to this URL after each connector run that results in `STALE`.
  - If `ALERT_WEBHOOK_URL` is not set, fall back to `WARNING` log only (no crash).
  - Payload format: `{"source": "{source_name}", "status": "STALE", "last_success": "{ISO timestamp}", "run_id": "{run_id}", "error": "{error_message}"}`
  - Webhook POST timeout: 5 seconds. On failure: log `WARNING "Alert webhook delivery failed: {reason}"` — do NOT fail the ingestion run.
- **Security Note (BR-030)**: Webhook payload must not include API tokens, passwords, or stack traces.

---

## 5. Database Requirements

### NFR-DB-01: PostgreSQL Connection Pool
- **Pool Size**: 2 (minimum connections maintained open)
- **Max Overflow**: 5 (maximum extra connections beyond pool size; total max = 7)
- **Pool Timeout**: 30 seconds (time to wait for a connection before raising error)
- **Rationale**: Ingestion service runs one connector at a time (sequential); peak DB concurrency is low (1-2 concurrent writes). Minimal pool avoids excessive DB connections on a shared PoC instance.
- **Implementation**: SQLAlchemy `create_engine(..., pool_size=2, max_overflow=5, pool_timeout=30, pool_pre_ping=True)`. `pool_pre_ping=True` validates connections before use (handles idle connection drops).

### NFR-DB-02: Data Retention — IngestionRun Records
- **Requirement**: All `IngestionRun` records are retained indefinitely.
- **Rationale**: Consistent with overall requirements (Q11=A: retain all data indefinitely). IngestionRun records serve as an operational audit trail — no purge logic required.
- **Implementation**: No scheduled cleanup job for `IngestionRun` table.

---

## 6. Concurrency & Scheduler Requirements

### NFR-SCHED-01: Distributed Lock for Scheduler
- **Requirement**: Use a PostgreSQL advisory lock to prevent duplicate ingestion pipeline runs if the service is accidentally started twice (e.g., during hot-reload in development or multiple container replicas).
- **Implementation**:
  - Before `run_all()` executes, acquire `pg_try_advisory_lock(INGESTION_ADVISORY_LOCK_ID)` where `INGESTION_ADVISORY_LOCK_ID` is a fixed integer constant (e.g., `123456789`).
  - If lock is NOT acquired (another process holds it): log `WARNING "Ingestion run skipped — another instance is running"` and return immediately.
  - Lock is automatically released when the DB connection closes (session-level advisory lock).
- **Rationale**: BR-025 (source-level run concurrency check) still applies within a single process. The advisory lock is the first guard at the pipeline level.

---

## 7. KLAS Web Scraping Requirements

### NFR-KLAS-01: Inter-Page Request Delay
- **Requirement**: No deliberate delay between KLAS page requests.
- **Rationale**: KLAS is an internal Innovaccer system with low traffic. For PoC, scraping speed is acceptable. Polite delay is deferred to production hardening if KLAS admins request it.
- **Implementation**: Sequential HTTP requests with no `time.sleep()`. HTTP read timeout (NFR-REL-01) is the only throttle.

---

## Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-01 | N/A | — | No auth layer in ingestion service |
| SECURITY-02 | N/A | — | No user input in ingestion |
| SECURITY-03 | Yes | Compliant | NFR-OBS-01: credentials redacted at all log levels |
| SECURITY-04 | N/A | — | No user-facing API in this unit |
| SECURITY-05 | N/A | — | No data encryption at rest decisions in this unit |
| SECURITY-06 | N/A | — | No auth tokens from users |
| SECURITY-07 | N/A | — | No user session management |
| SECURITY-08 | N/A | — | PoC exception already noted |
| SECURITY-09 | N/A | — | No external user input |
| SECURITY-10 | N/A | — | No data masking for signals (no PII confirmed) |
| SECURITY-11 | N/A | — | No secrets in this unit beyond env vars |
| SECURITY-12 | Yes | Compliant | All credentials via env vars (BR-029); NFR-REL-01 validates env var values |
| SECURITY-13 | N/A | — | No dependency scanning in this NFR stage |
| SECURITY-14 | N/A | — | No audit log for user actions (no user-facing actions) |
| SECURITY-15 | Yes | Compliant | NFR-REL-02: all external calls wrapped in retry + ConnectorError handling |
