# Logical Components — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Overview

NFR design introduces the following logical components into UNIT-01. These are design-level constructs that sit alongside or within the components defined in the Application Design phase. They do not appear in the functional design but are required to implement the NFR patterns.

---

## Component Map

```
ingestion/
├── logging_config.py          [LC-01] Logging configuration and credential filter
├── db.py                      [LC-02] DB engine factory and session utilities
├── retry.py                   [LC-03] Retry mixin and TransientHTTPError
├── lock.py                    [LC-04] Pipeline advisory lock manager
├── alert.py                   [LC-05] Stale source webhook alerting
├── monitoring.py              [LC-06] Slow-run duration monitoring
│
├── connectors/
│   ├── base.py                Uses LC-01, LC-02, LC-03 via inheritance/injection
│   ├── jira.py                Uses LC-03 (per-request retry) + 429 handling
│   ├── salesforce.py          Uses LC-03 (per-request retry) + token refresh
│   ├── klas.py                Uses LC-03 (per-fetch retry) — method-level decorator
│   ├── confluence.py          Uses LC-03 (per-request retry)
│   └── gdrive.py              Uses LC-03 (per-request retry)
│
└── orchestrator.py            Uses LC-02, LC-04, LC-05, LC-06
```

---

## LC-01: LoggingConfigurator (`ingestion/logging_config.py`)

**Purpose**: Centralizes logging setup. Ensures credential redaction across all log records at all levels.

**Responsibilities**:
- Configure stdout `StreamHandler` with plain-text formatter
- Set log level from `LOG_LEVEL` env var (default: INFO)
- Attach `SensitiveDataFilter` to redact credential patterns in log messages
- Called once at service startup from `ingestion/main.py`

**Interface**:
```python
def configure_logging(level: str = "INFO") -> None
    """Set up ingestion logger hierarchy. Call once at startup."""

class SensitiveDataFilter(logging.Filter):
    """Redacts Authorization headers, Bearer tokens, api_key values from log records."""
    def filter(self, record: logging.LogRecord) -> bool
```

**Consumed by**: `ingestion/main.py` (startup), all connector modules (use named loggers under `ingestion.*`).

---

## LC-02: DB Engine Factory (`ingestion/db.py`)

**Purpose**: Creates and owns the single shared SQLAlchemy engine with pool configuration. Provides session context manager utilities.

**Responsibilities**:
- Read `DATABASE_URL`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` from env (with defaults 2/5)
- Create engine with `pool_pre_ping=True`, `pool_timeout=30`
- Enable SQLAlchemy echo when `LOG_LEVEL=DEBUG`
- Provide `get_session()` context manager for connectors to use

**Interface**:
```python
def create_db_engine() -> Engine
    """Create SQLAlchemy engine from env config. Call once at startup."""

@contextmanager
def get_session(engine: Engine) -> Generator[Session, None, None]
    """Yield a Session, commit on exit, rollback on exception, always close."""
```

**Consumed by**: All connectors (for upsert writes), `IngestionOrchestrationService` (for `IngestionRun` and `SourceFreshness` updates), `IngestionLockManager` (LC-04).

---

## LC-03: RetryableHTTPMixin (`ingestion/retry.py`)

**Purpose**: Provides reusable HTTP-with-retry methods for API-based connectors. Implements DP-01 (per-request retry) and DP-02 (per-fetch retry for KLAS) via a shared base class and a standalone decorator.

**Responsibilities**:
- Define `TransientHTTPError` exception for HTTP 5xx responses
- Provide `_get_with_retry()` and `_post_with_retry()` methods with tenacity decoration
- Provide `per_fetch_retry` decorator factory for KLAS-style method-level retry (longer backoff min)
- Read timeout from `self._timeout` set by `BaseConnector.__init__()` via DP-03

**Interface**:
```python
class TransientHTTPError(Exception):
    """Raised when an HTTP 5xx response is received; triggers tenacity retry."""
    def __init__(self, status_code: int)

class RetryableHTTPMixin:
    """Mixin providing per-request retry for API-based connectors."""
    _timeout: tuple[int, int]   # set by BaseConnector via DP-03

    def _get_with_retry(self, url: str, **kwargs) -> requests.Response
    def _post_with_retry(self, url: str, **kwargs) -> requests.Response

def per_fetch_retry(func):
    """
    Decorator for KLAS-style per-fetch-method retry.
    Applies 3-retry exponential backoff (min=5s, max=60s) on
    ConnectionError, Timeout, and KLASSessionError.
    """
```

**Consumed by**:
- `BaseConnector` inherits `RetryableHTTPMixin` → all API connectors inherit per-request retry
- `KLASConnector.fetch_verbatims()` applies `@per_fetch_retry` decorator (does NOT inherit per-request retry for page fetches — uses session directly to maintain cookie state)

---

## LC-04: IngestionLockManager (`ingestion/lock.py`)

**Purpose**: Implements DP-04 (Pool-Reuse Advisory Lock). Provides a context manager that acquires a PostgreSQL advisory lock on a pool connection and releases it on exit.

**Responsibilities**:
- Check out one connection from the engine pool
- Acquire `pg_try_advisory_lock(PIPELINE_LOCK_ID)`
- Return whether lock was acquired (True/False) — caller skips pipeline if False
- Hold connection open for the duration of the `with` block
- Release lock automatically on context exit (connection close)

**Interface**:
```python
PIPELINE_LOCK_ID: int = 123456789  # fixed application constant

class IngestionLockManager:
    def __init__(self, engine: Engine)

    @contextmanager
    def acquire(self) -> Generator[bool, None, None]:
        """
        Context manager. Yields True if lock acquired, False if already held.
        Lock released when context exits.

        Usage:
            with lock_manager.acquire() as acquired:
                if not acquired:
                    return
                # do work
        """
```

**Consumed by**: `IngestionOrchestrationService.run_all()` — wraps the entire pipeline execution.

---

## LC-05: AlertWebhookService (`ingestion/alert.py`)

**Purpose**: Implements DP-06 (Best-Effort Webhook Alerting). Delivers stale source notifications to a configured Slack-compatible webhook URL.

**Responsibilities**:
- Read `ALERT_WEBHOOK_URL` from env on each call (allows runtime config changes without restart)
- POST JSON stale-alert payload with 5s timeout
- Log WARNING if URL not configured (no exception)
- Log WARNING if POST fails (no exception — never fails the ingestion run)
- Sanitize payload: no credentials, no stack traces (BR-021, BR-030)

**Interface**:
```python
class AlertWebhookService:
    WEBHOOK_TIMEOUT: int = 5  # seconds

    def notify_stale(
        self,
        source_name: str,
        last_success_at: datetime | None,
        run_id: UUID,
        error_message: str | None
    ) -> None:
        """
        Send a stale-source alert. Best-effort — never raises.
        No-op if ALERT_WEBHOOK_URL not configured.
        """
```

**Payload schema**:
```json
{
    "source": "JIRA_JSD",
    "status": "STALE",
    "last_success": "2026-03-17T02:00:01Z",
    "run_id": "uuid-here",
    "error": "Connection error during fetch stage"
}
```

**Consumed by**: `IngestionOrchestrationService` — called after each connector run that produces `FAILED` or `PARTIAL` status resulting in STALE transition.

---

## LC-06: RunDurationMonitor (`ingestion/monitoring.py`)

**Purpose**: Implements DP-08 (Slow-Run Duration Monitoring). Tracks wall-clock time for pipeline and per-connector runs; emits WARNING logs if thresholds are exceeded.

**Responsibilities**:
- Record start time (`time.monotonic()`)
- On completion: compute elapsed, log INFO summary, log WARNING if threshold exceeded
- Read thresholds from env vars with defaults

**Interface**:
```python
class RunDurationMonitor:
    def __init__(
        self,
        pipeline_warn_seconds: int,   # from INGESTION_SLOW_RUN_WARN_SECONDS, default 3600
        connector_warn_seconds: int   # from CONNECTOR_SLOW_RUN_WARN_SECONDS, default 600
    )

    @contextmanager
    def track_pipeline(self) -> Generator[None, None, None]:
        """Context manager for full pipeline run duration tracking."""

    @contextmanager
    def track_connector(self, source_name: str) -> Generator[None, None, None]:
        """Context manager for per-connector run duration tracking."""
```

**Usage**:
```python
# In IngestionOrchestrationService.run_all():
with monitor.track_pipeline():
    for connector in connectors:
        with monitor.track_connector(connector.source_name):
            run_connector(connector)
```

**Consumed by**: `IngestionOrchestrationService.run_all()`.

---

## Integration Summary

```
IngestionOrchestrationService.run_all()
    |
    |-- [LC-06] monitor.track_pipeline()        <-- outer timing wrapper
    |-- [LC-04] lock_manager.acquire()          <-- advisory lock (pool connection)
    |       if not acquired: return
    |
    |-- for each connector:
    |       [LC-06] monitor.track_connector()   <-- per-connector timing
    |       connector.run(since)
    |           |-- [LC-03] _get_with_retry()   <-- per-request retry (API connectors)
    |           |-- [LC-03] @per_fetch_retry    <-- per-fetch retry (KLAS only)
    |           |-- [LC-02] get_session()       <-- DB write session
    |
    |-- if STALE:
    |       [LC-05] alert_service.notify_stale()  <-- webhook delivery
    |
    v
    [LC-01] SensitiveDataFilter                 <-- applied to ALL log records

BaseConnector.__init__()
    |-- [LC-03] RetryableHTTPMixin              <-- inherited
    |-- [LC-03] _timeout = (connect_t, read_t)  <-- DP-03
    |-- [LC-02] engine (injected)
```

---

## Security Extension Compliance

| Rule | Applicable | Status | Notes |
|---|---|---|---|
| SECURITY-03 | Yes | Compliant | LC-01 SensitiveDataFilter redacts creds at all log levels |
| SECURITY-12 | Yes | Compliant | LC-02 reads DATABASE_URL from env; LC-03 timeout from env; LC-05 reads ALERT_WEBHOOK_URL from env |
| SECURITY-15 | Yes | Compliant | LC-03 wraps all external calls; LC-05 wraps webhook POST — all exceptions caught and handled |
