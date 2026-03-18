# Tech Stack Decisions — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Decision Overview

| Decision | Choice | Rationale |
|---|---|---|
| HTTP client library | `requests` | Battle-tested, simple API, supports timeout tuple, widely used |
| Retry library | `tenacity` | Declarative retry policy, supports exponential backoff, exception filters |
| DB ORM / connection | `SQLAlchemy` (Core + ORM) | Already selected for project; connection pooling built-in |
| DB connection pool | SQLAlchemy pool (size=2, overflow=5) | Minimal config for PoC sequential connector runs |
| Scheduler | `APScheduler` BackgroundScheduler | Already decided in Application Design |
| Distributed lock | PostgreSQL advisory lock (`pg_try_advisory_lock`) | No extra infra; uses existing PostgreSQL instance |
| Logging | Python stdlib `logging` | Zero extra dependency; sufficient for plain text PoC logs |
| Webhook delivery | `requests` (reuse HTTP client) | No extra library; simple POST call |
| PDF text extraction | `pdfminer.six` | Pure Python, no native deps, handles Google Drive PDF export |
| HTML/ADF parsing | `beautifulsoup4` (`bs4`) | Used for KLAS scraping and Confluence ADF-to-text conversion |
| Web scraping session | `requests.Session` | Cookie handling for KLAS login; no browser automation needed for PoC |

---

## TSD-01: HTTP Client — `requests`

**Library**: `requests` (PyPI: `requests`)
**Version constraint**: `requests>=2.31.0`

**Usage**:
- All outbound HTTP calls: JIRA REST API, Salesforce REST API, KLAS web scraping, Confluence REST API, Google Drive API
- Timeout: `timeout=(CONNECTOR_CONNECT_TIMEOUT, CONNECTOR_READ_TIMEOUT)` on every call

**Why not `httpx`**:
- `httpx` adds async capability not needed for sequential ingestion
- `requests` is simpler, more familiar, sufficient for PoC synchronous flows

---

## TSD-02: Retry Logic — `tenacity`

**Library**: `tenacity` (PyPI: `tenacity`)
**Version constraint**: `tenacity>=8.2.0`

**Configuration pattern** (applied to all connector fetch methods):
```python
from tenacity import (
    retry, stop_after_attempt, wait_exponential,
    retry_if_exception_type
)

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=32),
    retry=retry_if_exception_type((
        requests.exceptions.ConnectionError,
        requests.exceptions.Timeout,
        TransientHTTPError  # raised internally on HTTP 5xx
    )),
    reraise=True
)
def _fetch_with_retry(self, url, **kwargs):
    response = self.session.get(url, timeout=self._timeout, **kwargs)
    if response.status_code >= 500:
        raise TransientHTTPError(response.status_code)
    return response
```

**JIRA-specific 429 handling**: Remains as custom backoff (`min(2^attempt, 32)`s) per BR-011, implemented inside the connector before `tenacity` wrapping (JIRA checks for 429 before delegating to generic retry).

---

## TSD-03: Database ORM — SQLAlchemy

**Library**: `SQLAlchemy` (PyPI: `sqlalchemy`) + `psycopg2-binary`
**Version constraints**: `sqlalchemy>=2.0.0`, `psycopg2-binary>=2.9.0`

**Engine configuration**:
```python
engine = create_engine(
    DATABASE_URL,
    pool_size=2,
    max_overflow=5,
    pool_timeout=30,
    pool_pre_ping=True,   # validates connection before use
    echo=False            # set True only when LOG_LEVEL=DEBUG
)
```

**Session factory**: `sessionmaker(bind=engine)` — one session per connector run, closed on completion.

---

## TSD-04: Distributed Lock — PostgreSQL Advisory Lock

**Mechanism**: `pg_try_advisory_lock(lock_id bigint)` — session-level advisory lock.

**Lock ID**: `INGESTION_ADVISORY_LOCK_ID = 123456789` (hardcoded constant; unique per application by convention).

**Implementation pattern**:
```python
def acquire_pipeline_lock(conn) -> bool:
    result = conn.execute(
        text("SELECT pg_try_advisory_lock(:lock_id)"),
        {"lock_id": INGESTION_ADVISORY_LOCK_ID}
    )
    return result.scalar()

# In IngestionOrchestrationService.run_all():
with engine.connect() as conn:
    if not acquire_pipeline_lock(conn):
        logger.warning("Ingestion run skipped — another instance holds the pipeline lock")
        return
    # proceed with connector runs
    # lock is released when `conn` closes
```

**Why advisory locks over a `scheduler_lock` table**:
- No additional table to create/maintain
- Automatically released on connection close (no stale lock cleanup needed)
- Native PostgreSQL feature, zero extra dependencies

---

## TSD-05: Logging — Python stdlib `logging`

**Library**: Python stdlib `logging` — no extra dependency.

**Logger hierarchy**:
```
ingestion                           (root ingestion logger)
├── ingestion.orchestrator          (IngestionOrchestrationService)
├── ingestion.scheduler             (IngestionScheduler)
├── ingestion.connectors.jira       (JIRAConnector)
├── ingestion.connectors.salesforce (SalesforceConnector)
├── ingestion.connectors.klas       (KLASConnector)
├── ingestion.connectors.confluence (ConfluenceConnector)
└── ingestion.connectors.gdrive     (GoogleDriveConnector)
```

**Handler setup** (in `ingestion/logging_config.py`):
```python
import logging, sys

def configure_logging(level: str = "INFO"):
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s — %(message)s"
    ))
    root = logging.getLogger("ingestion")
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(handler)
```

---

## TSD-06: Webhook Delivery — `requests` (reused)

No additional library. Webhook POST reuses the `requests` library already in requirements.

**Delivery timeout**: 5 seconds (hardcoded — not configurable for PoC).

---

## TSD-07: PDF Text Extraction — `pdfminer.six`

**Library**: `pdfminer.six` (PyPI: `pdfminer.six`)
**Version constraint**: `pdfminer.six>=20221105`

**Usage**: Google Drive PDF export — extract text from binary PDF content.

**Why `pdfminer.six`**:
- Pure Python, no native binary deps (avoids `poppler` install complexity on PoC dev machines)
- Sufficient quality for product documents (roadmaps, user guides)
- `PyPDF2` / `pypdf` are alternatives but `pdfminer.six` has better text layout extraction

---

## TSD-08: HTML Parsing — `beautifulsoup4`

**Library**: `beautifulsoup4` (PyPI: `beautifulsoup4`) + `lxml` parser
**Version constraints**: `beautifulsoup4>=4.12.0`, `lxml>=4.9.0`

**Usage**:
1. **KLAS web scraping**: Parse HTML pages to extract verbatim feedback items
2. **Confluence ADF-to-text**: Confluence `body.storage` returns HTML-like storage format — use BeautifulSoup to extract text nodes, preserving paragraph breaks

**Parser**: `lxml` (faster than `html.parser`, handles malformed HTML better)

---

## TSD-09: Google Drive / Google Auth — `google-api-python-client`

**Libraries**:
- `google-api-python-client>=2.100.0`
- `google-auth>=2.23.0`
- `google-auth-httplib2>=0.1.1`

**Authentication**: Service account key file path from `GOOGLE_SERVICE_ACCOUNT_KEY_PATH` env var.

**Scopes**: `['https://www.googleapis.com/auth/drive.readonly']`

---

## Full Requirements.txt Additions (UNIT-01 specific)

The following packages are added to the project's `requirements.txt` for UNIT-01:

```
# HTTP client and retry
requests>=2.31.0
tenacity>=8.2.0

# Database
sqlalchemy>=2.0.0
psycopg2-binary>=2.9.0

# Scheduling (APScheduler — already planned)
apscheduler>=3.10.0

# KLAS scraping and Confluence HTML parsing
beautifulsoup4>=4.12.0
lxml>=4.9.0

# Google Drive
google-api-python-client>=2.100.0
google-auth>=2.23.0
google-auth-httplib2>=0.1.1

# PDF extraction
pdfminer.six>=20221105

# Salesforce API
simple-salesforce>=1.12.0
```

**Note on `simple-salesforce`**: Provides SOQL query helpers and OAuth2 token management for Salesforce REST API. Reduces boilerplate for pagination (`nextRecordsUrl`) and token refresh.

---

## Environment Variables — Complete Reference (UNIT-01)

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | (required) | PostgreSQL connection string |
| `CONNECTOR_CONNECT_TIMEOUT` | `10` | HTTP connect timeout in seconds (all connectors) |
| `CONNECTOR_READ_TIMEOUT` | `30` | HTTP read timeout in seconds (all connectors) |
| `LOG_LEVEL` | `INFO` | Log level: DEBUG / INFO / WARNING / ERROR |
| `ALERT_WEBHOOK_URL` | (optional) | Slack/email webhook URL for STALE source alerts |
| `INGESTION_SCHEDULE_HOUR` | `2` | UTC hour for daily scheduled ingestion |
| `INGESTION_SLOW_RUN_WARN_SECONDS` | `3600` | Warn if pipeline exceeds this duration |
| `CONNECTOR_SLOW_RUN_WARN_SECONDS` | `600` | Warn if a single connector exceeds this duration |
| `JIRA_BASE_URL` | (required) | JIRA instance base URL |
| `JIRA_API_TOKEN` | (required) | JIRA API token |
| `JIRA_USER_EMAIL` | (required) | JIRA user email for Basic Auth |
| `JIRA_JSD_PROJECT` | (required) | JIRA Service Desk project key |
| `JIRA_IPD_PROJECT` | (required) | JIRA Ideas project key |
| `SF_INSTANCE_URL` | (required) | Salesforce instance URL |
| `SF_CLIENT_ID` | (required) | Salesforce OAuth2 client ID |
| `SF_CLIENT_SECRET` | (required) | Salesforce OAuth2 client secret |
| `KLAS_TARGET_URL` | (required) | KLAS feedback listing URL |
| `KLAS_USERNAME` | (required) | KLAS login username |
| `KLAS_PASSWORD` | (required) | KLAS login password |
| `CONFLUENCE_BASE_URL` | (required) | Confluence instance base URL |
| `CONFLUENCE_API_TOKEN` | (required) | Confluence API token |
| `CONFLUENCE_USER_EMAIL` | (required) | Confluence user email |
| `CONFLUENCE_PAGE_IDS` | (required) | Comma-separated list of Confluence page IDs to ingest |
| `GOOGLE_SERVICE_ACCOUNT_KEY_PATH` | (required) | Path to Google service account JSON key file |
| `GOOGLE_DRIVE_FOLDER_IDS` | (required) | Comma-separated Google Drive folder IDs to ingest |
