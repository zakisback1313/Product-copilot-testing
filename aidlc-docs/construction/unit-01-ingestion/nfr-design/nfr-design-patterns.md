# NFR Design Patterns — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Pattern Index

| ID | Pattern | NFR Source | Applies To |
|---|---|---|---|
| DP-01 | Per-Request Retry with Exponential Backoff | NFR-REL-02 | JIRA, Salesforce, Confluence, Google Drive connectors |
| DP-02 | Per-Fetch-Method Retry for Stateful Sessions | NFR-REL-02 | KLAS connector (web scraping) |
| DP-03 | Configurable HTTP Timeout | NFR-REL-01 | All connectors |
| DP-04 | Pool-Reuse Advisory Lock | NFR-SCHED-01 | IngestionOrchestrationService |
| DP-05 | Tiered Logging with Environment Control | NFR-OBS-01/02/03 | All ingestion components |
| DP-06 | Best-Effort Webhook Alerting | NFR-ALERT-01 | IngestionOrchestrationService |
| DP-07 | Minimal SQLAlchemy Connection Pool | NFR-DB-01 | All DB write operations |
| DP-08 | Slow-Run Duration Monitoring | NFR-PERF-01/02 | IngestionOrchestrationService |

---

## DP-01: Per-Request Retry with Exponential Backoff

**Applies to**: JIRA, Salesforce, Confluence, Google Drive connectors (all API-based connectors).

**Pattern**: Retry is applied at the individual HTTP request level. If a paginated fetch encounters a transient error on page N, only the HTTP call for page N is retried — the already-processed pages (1 to N-1) are not re-fetched. This is safe because upsert semantics handle re-encountered records idempotently.

**Design**:
```
RetryableHTTPMixin
    _get_with_retry(url, **kwargs) -> Response
        @tenacity.retry(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=2, max=32),
            retry=retry_if_exception_type((
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
                TransientHTTPError       <-- raised internally on HTTP 5xx
            )),
            reraise=True                 <-- raises ConnectorError after 3 failures
        )
        response = session.get(url, timeout=self._timeout, **kwargs)
        if response.status_code >= 500:
            raise TransientHTTPError(response.status_code)
        return response

    _post_with_retry(url, **kwargs) -> Response
        (same pattern)
```

**Pagination interaction**:
```
fetch_ideas(since):
    page = 0
    while True:
        response = self._get_with_retry(url, params={startAt: page, ...})  <-- retry per page
        records = response.json()['values']
        if not records: break
        upsert(records)  <-- upsert is idempotent; safe if retried
        page += len(records)
```

**JIRA-specific 429 (Rate Limit)**:
The JIRA connector checks for HTTP 429 BEFORE delegating to `_get_with_retry`. A 429 is NOT a transient error (it's not a 5xx); it is handled with a separate `_handle_rate_limit()` method that applies `min(2^attempt, 32)`s backoff. The tenacity wrapper does not see 429.

**Error propagation**:
After 3 tenacity retries exhausted, `tenacity` re-raises `TransientHTTPError` or `ConnectionError`. The connector catches this and raises `ConnectorError(stage='fetch')` to the orchestrator.

---

## DP-02: Per-Fetch-Method Retry for Stateful Sessions (KLAS)

**Applies to**: KLAS connector only.

**Rationale**: KLAS uses a `requests.Session` with login state (cookies). A per-request retry would retry the raw HTTP call without awareness of session state — if the session expires mid-scrape, retrying the page fetch would return the login redirect page, not the data. It is safer to retry the full `fetch_verbatims()` method, which re-establishes the session from scratch.

**Design**:
```
KLASConnector
    @tenacity.retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=5, max=60),
        retry=retry_if_exception_type((
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout,
            KLASSessionError             <-- raised on login failure or session expiry
        )),
        reraise=True
    )
    fetch_verbatims(since: datetime | None):
        session = requests.Session()
        _login(session)                  <-- re-login on every retry attempt
        _paginate_and_collect(session, since)
```

**Backoff**: Longer minimum backoff (5s min vs 2s) because re-login adds overhead and KLAS may enforce session rate limiting.

**Single-item parse errors (BR-015)**: Parse errors on individual verbatim items do NOT trigger a retry. They are logged as WARNING and skipped. Only session-level errors trigger the method-level retry.

---

## DP-03: Configurable HTTP Timeout

**Applies to**: All connectors.

**Pattern**: Both connect timeout and read timeout are read from environment variables at connector initialization and stored on the connector instance. Passed as a tuple to every `requests` call.

**Design**:
```
BaseConnector.__init__():
    connect_timeout = int(os.environ.get('CONNECTOR_CONNECT_TIMEOUT', 10))
    read_timeout    = int(os.environ.get('CONNECTOR_READ_TIMEOUT', 30))
    self._timeout   = (connect_timeout, read_timeout)

# Usage in every HTTP call:
response = self._get_with_retry(url, timeout=self._timeout)
```

**Validation**: If env var values are not valid positive integers, `ValueError` is raised at startup — fast-fail before any connector runs.

---

## DP-04: Pool-Reuse Advisory Lock

**Applies to**: `IngestionOrchestrationService.run_all()`.

**Pattern**: A single DB connection is checked out from the SQLAlchemy pool at the start of `run_all()`. The PostgreSQL advisory lock is acquired on this connection. The connection is held (not returned to pool) for the duration of the pipeline run. When `run_all()` exits (normally or via exception), the connection is closed, which releases the advisory lock automatically.

**Design**:
```
IngestionOrchestrationService
    PIPELINE_LOCK_ID = 123456789  # fixed constant

    run_all():
        with engine.connect() as lock_conn:
            acquired = lock_conn.execute(
                text("SELECT pg_try_advisory_lock(:id)"),
                {"id": self.PIPELINE_LOCK_ID}
            ).scalar()

            if not acquired:
                logger.warning("Pipeline skipped — another instance holds the lock")
                return

            # Pipeline runs here — lock_conn stays open
            for connector in self._connectors:
                self._run_connector(connector)

        # lock_conn.__exit__ closes connection -> advisory lock released automatically
```

**Pool impact**: During a pipeline run, the pool has 1 connection checked out (the lock connection). Connectors use separate sessions for their DB writes (checked out from pool as needed, returned after each upsert batch). Peak connections = 1 (lock) + 1 (active write) = 2, matching the pool_size=2 configuration.

**BR-025 relationship**: BR-025 checks `IngestionRun.status == RUNNING` per-source. DP-04 is the process-level guard. Both coexist — DP-04 prevents duplicate pipelines across processes; BR-025 prevents duplicate per-source runs within a process.

---

## DP-05: Tiered Logging with Environment Control

**Applies to**: All ingestion components.

**Pattern**: A single `configure_logging()` function is called once at service startup. All ingestion modules use named loggers under the `ingestion.*` hierarchy. Log level is set from `LOG_LEVEL` env var.

**Design**:
```
ingestion/logging_config.py

SENSITIVE_PATTERNS = [
    r'Authorization:\s*\S+',
    r'Bearer\s+\S+',
    r'api[_-]?key["\s:=]+\S+',
    r'password["\s:=]+\S+',
]

class SensitiveDataFilter(logging.Filter):
    def filter(self, record):
        for pattern in SENSITIVE_PATTERNS:
            record.msg = re.sub(pattern, '[REDACTED]', str(record.msg), flags=re.I)
        return True

def configure_logging(level: str = "INFO"):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s — %(message)s"
    ))
    handler.addFilter(SensitiveDataFilter())

    root = logging.getLogger("ingestion")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(handler)
    root.propagate = False
```

**Log level determination**:
```
# ingestion/main.py (entry point)
log_level = os.environ.get('LOG_LEVEL', 'INFO')
configure_logging(log_level)
```

**Credential redaction**: `SensitiveDataFilter` applies regex redaction on all log records at all levels, satisfying BR-030 and SECURITY-03.

---

## DP-06: Best-Effort Webhook Alerting

**Applies to**: `IngestionOrchestrationService` — called after each connector that results in STALE status.

**Pattern**: Fire-and-forget webhook POST. Failures do not affect ingestion run status. If `ALERT_WEBHOOK_URL` is not configured, the pattern degrades gracefully to a WARNING log.

**Design**:
```
AlertWebhookService
    WEBHOOK_TIMEOUT = 5  # seconds, hardcoded

    notify_stale(source_name, last_success, run_id, error_message):
        url = os.environ.get('ALERT_WEBHOOK_URL')
        if not url:
            logger.warning(f"Source {source_name} is STALE (no webhook configured)")
            return

        payload = {
            "source": source_name,
            "status": "STALE",
            "last_success": last_success.isoformat() if last_success else None,
            "run_id": str(run_id),
            "error": error_message  # BR-021: sanitized, no creds/stack traces
        }
        try:
            response = requests.post(url, json=payload, timeout=self.WEBHOOK_TIMEOUT)
            response.raise_for_status()
            logger.info(f"Stale alert sent for {source_name}")
        except Exception as e:
            logger.warning(f"Alert webhook delivery failed for {source_name}: {e}")
            # DO NOT re-raise — webhook failure must not affect ingestion run
```

**Call site** (in orchestrator):
```
if run_result.status in (FAILED, STALE):
    mark_stale(source_name)
    alert_service.notify_stale(source_name, last_success_at, run_id, error_message)
```

---

## DP-07: Minimal SQLAlchemy Connection Pool

**Applies to**: All DB write operations across all connectors.

**Pattern**: A single shared SQLAlchemy engine is created once at application startup with minimal pool configuration. All connectors receive the engine via dependency injection (not direct import). Each connector opens a session per upsert operation and closes it immediately after.

**Design**:
```
# ingestion/db.py
def create_db_engine() -> Engine:
    return create_engine(
        os.environ['DATABASE_URL'],
        pool_size=2,
        max_overflow=5,
        pool_timeout=30,
        pool_pre_ping=True,
        echo=(os.environ.get('LOG_LEVEL', 'INFO').upper() == 'DEBUG')
    )

# Usage in connectors:
with Session(engine) as session:
    session.merge(raw_signal)   # upsert via merge
    session.commit()
```

`pool_pre_ping=True` sends a `SELECT 1` before yielding a connection — prevents stale connection errors after long idle periods between connector runs.

---

## DP-08: Slow-Run Duration Monitoring

**Applies to**: `IngestionOrchestrationService` (pipeline level) and each connector runner (connector level).

**Pattern**: Record start time, compute elapsed on completion, emit WARNING if elapsed exceeds configured threshold. No hard termination.

**Design**:
```
# Pipeline level
pipeline_start = time.monotonic()
# ... run all connectors ...
elapsed = time.monotonic() - pipeline_start
logger.info(f"Pipeline complete. Duration: {elapsed:.1f}s. Records: {total_upserted}")
warn_threshold = int(os.environ.get('INGESTION_SLOW_RUN_WARN_SECONDS', 3600))
if elapsed > warn_threshold:
    logger.warning(f"Pipeline exceeded slow-run threshold ({warn_threshold}s): {elapsed:.1f}s")

# Connector level
connector_start = time.monotonic()
# ... run connector ...
connector_elapsed = time.monotonic() - connector_start
logger.info(f"{source_name} complete. Duration: {connector_elapsed:.1f}s. Fetched: {fetched}. Upserted: {upserted}")
conn_warn_threshold = int(os.environ.get('CONNECTOR_SLOW_RUN_WARN_SECONDS', 600))
if connector_elapsed > conn_warn_threshold:
    logger.warning(f"{source_name} exceeded slow-connector threshold ({conn_warn_threshold}s): {connector_elapsed:.1f}s")
```
