# Code Generation Plan — UNIT-01: Data Ingestion Service

**Phase**: CONSTRUCTION — Code Generation
**Unit Directory**: `ingestion/`
**Stories**: STR-001, STR-002, STR-003, STR-004, STR-005, STR-026, STR-027 (7 stories, all Must Have)
**Project Type**: Greenfield — Layered Monorepo

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-01: Data Ingestion Service |
| Implementation Order | 1st — no dependencies on other units |
| Components | COMP-01 (JIRA), COMP-02 (SF), COMP-03 (KLAS), COMP-04 (Confluence), COMP-05 (GDrive), COMP-06 (Scheduler), SVC-01 (Orchestration) |
| NFR Components | LC-01 (Logging), LC-02 (DB), LC-03 (Retry), LC-04 (Lock), LC-05 (Alert), LC-06 (Monitor) |
| Database tables owned | `ingested_signals`, `ingested_documents`, `ingestion_runs`, `source_freshness` |
| External APIs | JIRA REST v3, Salesforce REST OAuth2, KLAS web scrape, Confluence REST, Google Drive API v3 |
| Tech stack additions | `requests`, `tenacity`, `sqlalchemy`, `psycopg2-binary`, `apscheduler`, `beautifulsoup4`, `lxml`, `pdfminer.six`, `simple-salesforce`, `google-api-python-client`, `click` |

---

## Story Traceability

| Story | Title | Implemented By |
|---|---|---|
| STR-001 | Configure JIRA data source connection | Step 12 (JIRAConnector) |
| STR-002 | Configure Salesforce data source connection | Step 13 (SalesforceConnector) |
| STR-003 | Configure KLAS data source (web scraping or export) | Step 14 (KLASConnector) |
| STR-004 | Configure Confluence data source connections | Step 15 (ConfluenceConnector) |
| STR-005 | Configure Google Drive data source connections | Step 16 (GoogleDriveConnector) |
| STR-026 | Manually trigger data refresh for a specific source | Step 18 (IngestionOrchestrationService), Step 20 (CLI) |
| STR-027 | Receive alerts when ingestion run fails | Step 19 (AlertWebhookService call in orchestrator) |

---

## Generation Steps

### Phase A: Project Structure Setup (Greenfield)

- [x] **Step 1** — Create `requirements.txt` (repo root)
  - All backend dependencies for all units (UNIT-01 packages as the initial set; placeholders noted for later units)
  - Packages: `requests`, `tenacity`, `sqlalchemy`, `psycopg2-binary`, `apscheduler`, `beautifulsoup4`, `lxml`, `pdfminer.six`, `simple-salesforce`, `google-api-python-client`, `google-auth`, `google-auth-httplib2`, `click`, `fastapi`, `uvicorn`, `pymilvus`, `python-dotenv`

- [x] **Step ** — Create `.env.example` (repo root)
  - Complete env var template from `tech-stack-decisions.md` env reference table
  - No real credentials; placeholder values only

- [x] **Step ** — Create `.gitignore` (repo root)
  - `.env`, `secrets/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `node_modules/`, `dist/`, `.DS_Store`

- [x] **Step ** — Create `db/base.py` (repo root)
  - SQLAlchemy `DeclarativeBase`, `engine` factory using `DATABASE_URL` env var
  - `get_session()` context manager
  - `init_db()` — calls `Base.metadata.create_all(engine)` at startup

- [x] **Step ** — Create `docker-compose.yml` (repo root)
  - Full compose file combining UNIT-01 ingestion service + shared infrastructure (postgres, etcd, minio, milvus)
  - Based on `deployment-architecture.md` + `shared-infrastructure.md` fragments
  - Placeholder comments for api, frontend services (added in UNIT-04/05)

---

### Phase B: NFR Logical Components

- [x] **Step ** — Create `ingestion/logging_config.py` (LC-01)
  - `configure_logging(level)` function
  - `SensitiveDataFilter` class — regex redaction for Authorization, Bearer, api_key, password patterns

- [x] **Step ** — Create `ingestion/retry.py` (LC-03)
  - `TransientHTTPError` exception class
  - `RetryableHTTPMixin` — `_get_with_retry()`, `_post_with_retry()` with tenacity decoration
  - `per_fetch_retry` decorator factory for KLAS-style method-level retry

- [x] **Step ** — Create `ingestion/lock.py` (LC-04)
  - `PIPELINE_LOCK_ID` constant
  - `IngestionLockManager` — context manager using `pg_try_advisory_lock`

- [x] **Step ** — Create `ingestion/alert.py` (LC-05)
  - `AlertWebhookService` — `notify_stale()` method, best-effort POST to `ALERT_WEBHOOK_URL`

- [x] **Step ** — Create `ingestion/monitoring.py` (LC-06)
  - `RunDurationMonitor` — `track_pipeline()` and `track_connector()` context managers

---

### Phase C: Domain Models

- [x] **Step ** — Create `ingestion/models.py`
  - SQLAlchemy ORM models: `RawSignal`, `RawDocument`, `IngestionRun`, `SourceFreshness`
  - Enums: `SourceType`, `IngestionStatus`, `FreshnessStatus`
  - All fields from `domain-entities.md`; uniqueness constraints and indexes

---

### Phase D: Connectors

- [x] **Step ** — Create `ingestion/connectors/__init__.py` + `ingestion/connectors/base_connector.py`
  - `BaseConnector` abstract class inheriting `RetryableHTTPMixin`
  - Abstract method: `run(since: datetime | None) -> ConnectorResult`
  - Shared init: timeout config from env vars, engine injection
  - `ConnectorError` exception, `ConnectorResult` dataclass

- [x] **Step ** — Create `ingestion/connectors/jira_connector.py` (COMP-01) → **STR-001**
  - `JIRAConnector` — Basic Auth with `JIRA_API_TOKEN`
  - `fetch_ideas()` — JIRA IPD: GET `/rest/api/3/search` with JQL `project=IPD AND updated >= since`; paginate; normalize to `RawDocument`
  - `fetch_jsd_tickets()` — JSD: JQL `project=JSD AND updated >= since`; normalize to `RawSignal`
  - HTTP 429 handling: custom backoff before tenacity retry
  - Full pagination until empty page

- [x] **Step ** — Create `ingestion/connectors/salesforce_connector.py` (COMP-02) → **STR-002**
  - `SalesforceConnector` — OAuth2 client credentials via `simple-salesforce`
  - `authenticate()` — POST to token endpoint; store token in memory only
  - `fetch_closed_lost_opportunities()` — SOQL query with `LastModifiedDate >= since`; paginate `nextRecordsUrl`
  - `apply_customer_identity_map()` — exact + fuzzy account name matching from loaded CSV
  - HTTP 401 token refresh logic (1 retry per BR-013)

- [x] **Step ** — Create `ingestion/connectors/klas_connector.py` (COMP-03) → **STR-003**
  - `KLASConnector` — `requests.Session` with login handling
  - `@per_fetch_retry` decorator on `fetch_verbatims()`
  - `_login()` — POST credentials to KLAS login form
  - Pagination with date-based stop (BR-014)
  - Per-item parse error isolation (BR-015)

- [x] **Step ** — Create `ingestion/connectors/confluence_connector.py` (COMP-04) → **STR-004**
  - `ConfluenceConnector` — Bearer token auth
  - `fetch_pages()` — GET each configured page ID; version-skip logic (BR-016)
  - `_convert_adf_to_text()` — BeautifulSoup HTML extraction from `body.storage`
  - Content truncation at 100,000 chars (BR-004)

- [x] **Step ** — Create `ingestion/connectors/gdrive_connector.py` (COMP-05) → **STR-005**
  - `GoogleDriveConnector` — Service account auth via `google-api-python-client`
  - `fetch_documents()` — list files per folder; MIME type filter (BR-017); HTTP 403 skip (BR-018)
  - `export_doc()` — Google Docs/Slides as text/plain; PDF via `pdfminer.six`
  - Content truncation at 100,000 chars

---

### Phase E: Orchestration & Scheduler

- [x] **Step ** — Create `ingestion/orchestration_service.py` (SVC-01) → **STR-026, STR-027**
  - `IngestionOrchestrationService`
  - `run_all()` — advisory lock, sequential connector loop, slow-run monitoring, stale alert calls
  - `run_source(source_name)` — manual trigger with rate limit check (BR-024)
  - `_update_source_freshness()` — update `SourceFreshness` table per BR-008/BR-020
  - `_record_run()` — write/update `IngestionRun` record
  - Load `CustomerIdentityMap` CSV at init

- [x] **Step ** — Create `ingestion/scheduler.py` (COMP-06)
  - `IngestionScheduler` — APScheduler `BackgroundScheduler`
  - `start()` — register daily cron job from `INGESTION_SCHEDULE_HOUR` env var
  - `stop()` — graceful shutdown

- [x] **Step ** — Create `ingestion/cli.py`
  - Click CLI: `run-all`, `run-connector --source <name>`, `status`
  - `status` command: queries `SourceFreshness` table and prints ASCII table

- [x] **Step ** — Create `ingestion/main.py`
  - Entry point: `configure_logging()`, `init_db()`, load CSV, start scheduler, block

---

### Phase F: Data Files

- [x] **Step ** — Create `ingestion/data/customer_identity_map.csv`
  - Header row + 3 example rows (dummy data — safe to commit)
  - Columns: `sf_account_id`, `sf_account_name`, `jsd_customer_id`, `jsd_customer_name`, `match_type`, `confidence_score`

---

### Phase G: Tests

- [x] **Step ** — Create `tests/__init__.py`, `tests/unit/__init__.py`, `tests/unit/ingestion/__init__.py`

- [x] **Step ** — Create `tests/unit/ingestion/conftest.py`
  - Shared pytest fixtures: mock engine, mock session, mock requests responses, sample RawSignal/RawDocument factories

- [x] **Step ** — Create `tests/unit/ingestion/test_models.py`
  - Test RawSignal uniqueness constraint logic, RawDocument version-skip, IngestionRun status transitions

- [x] **Step ** — Create `tests/unit/ingestion/test_retry.py`
  - Test `RetryableHTTPMixin`: verify retry on 5xx, no retry on 4xx, backoff behavior, ConnectorError after exhaustion

- [x] **Step ** — Create `tests/unit/ingestion/test_jira_connector.py`
  - Test `fetch_jsd_tickets()`: pagination, incremental since param, 429 backoff
  - Test `fetch_ideas()`: normalization to RawDocument

- [x] **Step ** — Create `tests/unit/ingestion/test_salesforce_connector.py`
  - Test OAuth2 token flow, SOQL construction, customer identity map matching (exact + fuzzy + unmatched)

- [x] **Step ** — Create `tests/unit/ingestion/test_klas_connector.py`
  - Test login, pagination stop on date, per-item parse error isolation, method-level retry on session failure

- [x] **Step ** — Create `tests/unit/ingestion/test_orchestration_service.py`
  - Test sequential connector execution, failure isolation (one connector fails, others continue)
  - Test rate limit check (BR-024), concurrent run guard (BR-025)
  - Test stale alert trigger (STR-027), advisory lock acquisition and skip behavior

---

### Phase H: Documentation

- [x] **Step ** — Create `aidlc-docs/construction/unit-01-ingestion/code/code-summary.md`
  - Summary of all files generated, story coverage, key design decisions, and known PoC limitations

---

## Total: 31 Steps

| Phase | Steps | Description |
|---|---|---|
| A: Project Structure | 1–5 | `requirements.txt`, `.env.example`, `.gitignore`, `db/base.py`, `docker-compose.yml` |
| B: NFR Components | 6–10 | `logging_config.py`, `retry.py`, `lock.py`, `alert.py`, `monitoring.py` |
| C: Domain Models | 11 | `ingestion/models.py` |
| D: Connectors | 12–17 | `base_connector.py`, 5 connector implementations |
| E: Orchestration | 18–21 | `orchestration_service.py`, `scheduler.py`, `cli.py`, `main.py` |
| F: Data Files | 22 | `customer_identity_map.csv` |
| G: Tests | 23–30 | `conftest.py` + 6 test modules |
| H: Documentation | 31 | `code-summary.md` |

---

## Notes

- **Schema migrations**: Using `Base.metadata.create_all()` for PoC (no Alembic). Migration tooling deferred to production.
- **`ingestion/` init files**: `ingestion/__init__.py` and `ingestion/connectors/__init__.py` created as part of Step 12.
- **Partial `docker-compose.yml`**: UNIT-01 generates the full file with placeholders for `api` and `frontend` services; those are filled in during UNIT-04 and UNIT-05 code generation.
- **`db/` directory**: `db/base.py` is a shared module used by all units. Created in UNIT-01 as the foundational unit; later units import from it.

---

## Plan Execution Checklist

- [x] Step 1 (analyze): Read unit context artifacts
- [x] Step 2 (plan): Create this code generation plan
- [x] Step 3 (approve): Plan approved (2026-03-18)
- [x] Step 4 (generate): Execute Steps 1–31 above — DONE (2026-03-18)
- [x] Step 5 (complete): Code Generation UNIT-01 approved (2026-03-18)
