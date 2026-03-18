# Code Summary — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Code Generation

---

## Files Generated

### Project Structure (repo root)
| File | Description |
|---|---|
| `requirements.txt` | All backend Python dependencies |
| `.env.example` | Env var template (no real values) |
| `.gitignore` | Ignores .env, secrets/, __pycache__, node_modules, etc. |
| `docker-compose.yml` | Full compose: ingestion + postgres + milvus stack (api/frontend placeholders) |
| `db/base.py` | Shared SQLAlchemy Base, engine factory, `init_db()`, `get_session()` |

### NFR Logical Components (`ingestion/`)
| File | LC | Description |
|---|---|---|
| `ingestion/logging_config.py` | LC-01 | `configure_logging()` + `SensitiveDataFilter` (credential redaction) |
| `ingestion/retry.py` | LC-03 | `RetryableHTTPMixin`, `TransientHTTPError`, `per_fetch_retry` decorator |
| `ingestion/lock.py` | LC-04 | `IngestionLockManager` — PostgreSQL advisory lock context manager |
| `ingestion/alert.py` | LC-05 | `AlertWebhookService` — stale source Slack/webhook notifications |
| `ingestion/monitoring.py` | LC-06 | `RunDurationMonitor` — pipeline and connector timing with WARNING thresholds |

### Domain Models
| File | Description |
|---|---|
| `ingestion/models.py` | `RawSignal`, `RawDocument`, `IngestionRun`, `SourceFreshness` + enums |

### Connectors
| File | Component | Story |
|---|---|---|
| `ingestion/connectors/base_connector.py` | BaseConnector | — |
| `ingestion/connectors/jira_connector.py` | COMP-01 | STR-001 |
| `ingestion/connectors/salesforce_connector.py` | COMP-02 | STR-002 |
| `ingestion/connectors/klas_connector.py` | COMP-03 | STR-003 |
| `ingestion/connectors/confluence_connector.py` | COMP-04 | STR-004 |
| `ingestion/connectors/gdrive_connector.py` | COMP-05 | STR-005 |

### Orchestration
| File | Component | Stories |
|---|---|---|
| `ingestion/orchestration_service.py` | SVC-01 | STR-026, STR-027 |
| `ingestion/scheduler.py` | COMP-06 | — |
| `ingestion/cli.py` | — | STR-026 (manual trigger CLI) |
| `ingestion/main.py` | — | Entry point |
| `ingestion/Dockerfile` | — | Container build |

### Data Files
| File | Description |
|---|---|
| `ingestion/data/customer_identity_map.csv` | Salesforce ↔ JSD crosswalk (3 example rows) |

### Tests (`tests/unit/ingestion/`)
| File | Covers |
|---|---|
| `conftest.py` | Shared fixtures: SQLite engine, sample data factories, mock helpers |
| `test_models.py` | RawSignal, RawDocument, SourceFreshness, enums |
| `test_retry.py` | RetryableHTTPMixin, per_fetch_retry, TransientHTTPError |
| `test_jira_connector.py` | JIRAConnector normalization, ADF text extraction, datetime parsing |
| `test_salesforce_connector.py` | Identity map (exact, fuzzy, unmatched, low confidence), opportunity normalization |
| `test_klas_connector.py` | Verbatim normalization, date parsing, parse error isolation |
| `test_orchestration_service.py` | Sequential execution, failure isolation, rate-limit, concurrent guard, stale alert |

---

## Story Coverage

| Story | Status | Implemented In |
|---|---|---|
| STR-001 Configure JIRA | ✅ | `jira_connector.py` |
| STR-002 Configure Salesforce | ✅ | `salesforce_connector.py` |
| STR-003 Configure KLAS | ✅ | `klas_connector.py` |
| STR-004 Configure Confluence | ✅ | `confluence_connector.py` |
| STR-005 Configure Google Drive | ✅ | `gdrive_connector.py` |
| STR-026 Manual trigger | ✅ | `orchestration_service.py`, `cli.py` |
| STR-027 Stale alerts | ✅ | `alert.py`, `orchestration_service.py` |

---

## Key Design Decisions

- **Per-request retry** (tenacity) for JIRA, Salesforce, Confluence, GDrive — retries only the failed HTTP call, not the full pagination sequence
- **Per-fetch retry** for KLAS — re-establishes login session on each retry attempt (stateful scraping)
- **Pool-reuse advisory lock** (`pg_try_advisory_lock`) — prevents duplicate pipeline runs without extra infrastructure
- **Best-effort alerting** — webhook POST failure never fails the ingestion run
- **Credential redaction** — `SensitiveDataFilter` applied to all log records at every level
- **Schema migration** — `Base.metadata.create_all()` used for PoC; Alembic deferred to production

## PoC Limitations

- KLAS HTML selectors (`_parse_verbatim_items`) use generic CSS selectors; must be adapted to actual KLAS page structure after first inspection
- `dateutil` library used in KLAS connector for flexible date parsing — add to `requirements.txt` if not already present (`python-dateutil`)
- Salesforce connector uses `simple-salesforce`; SOQL field names (`Reason__c`, `Product__c`) may need adjustment to match actual Salesforce org schema
- `python-dateutil` should be added to `requirements.txt` (used by KLAS connector)
