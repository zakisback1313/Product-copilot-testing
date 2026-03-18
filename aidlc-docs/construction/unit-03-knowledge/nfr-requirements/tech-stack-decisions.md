# Tech Stack Decisions — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## TSD-KNW-01: Vector Store Client — `pymilvus` (new dependency)

**Decision**: Use `pymilvus` (latest stable) with the `connections.connect()` + `Collection` API (Q7=A).

**Pattern**:
```python
from pymilvus import connections, Collection, CollectionSchema, FieldSchema, DataType, utility

connections.connect(
    alias="default",
    host=os.environ.get("MILVUS_HOST", "localhost"),
    port=int(os.environ.get("MILVUS_PORT", 19530)),
)
```

**Collection creation** (if not exists):
```python
if not utility.has_collection("signals_index"):
    schema = CollectionSchema(fields=[...], description="Enriched signals index")
    collection = Collection(name="signals_index", schema=schema)
    collection.create_index(field_name="embedding", index_params={"index_type": "AUTOINDEX"})
```

**New dependency**: `pymilvus>=2.3.0` — add to `requirements.txt`.

---

## TSD-KNW-02: Milvus Connection Env Vars

**Decision**: Milvus connection parameters are configurable via env vars (Q8=A):

| Variable | Default | Description |
|---|---|---|
| `MILVUS_HOST` | `localhost` | Milvus server hostname |
| `MILVUS_PORT` | `19530` | Milvus gRPC port |

Connection is established once at `MilvusIndexer.__init__()` and reused for the lifetime of the service.

---

## TSD-KNW-03: Milvus Retry — `tenacity` (already in requirements.txt)

**Decision**: Reuse `tenacity` for Milvus upsert retry logic (NFR-KNW-REL-01 — 3 attempts, exponential backoff).

**Pattern**:
```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from pymilvus.exceptions import MilvusException

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=8),
    retry=retry_if_exception_type((MilvusException, ConnectionRefusedError, OSError)),
    reraise=True,
)
def _upsert_with_retry(collection: Collection, data: list) -> None:
    collection.insert(data)
    collection.flush()
```

**No new dependency** — `tenacity` already in `requirements.txt`.

---

## TSD-KNW-04: Database Session — Shared `db/base.py` Engine

**Decision**: Reuse the shared `engine` from `db/base.py` for all `IndexingStatus`, `SourceFreshness`, and `FreshnessRun` writes (Q9=A).

**Pattern** (consistent with UNIT-01/02):
```python
from db.base import engine
from sqlalchemy.orm import Session

with Session(engine) as session:
    session.add(indexing_status_record)
    session.commit()
```

**No new dependency** — `sqlalchemy` already in `requirements.txt`.

---

## TSD-KNW-05: ILIKE Keyword Search — SQLAlchemy Core

**Decision**: Implement keyword search using SQLAlchemy ORM `.ilike()` method on `RawSignal.raw_text` and `RawDocument.raw_text` (BR-KNW-006).

**Pattern**:
```python
from sqlalchemy import or_

results = session.query(RawSignal).filter(
    RawSignal.raw_text.ilike(f"%{query}%"),
    *_build_signal_filters(filters)
).order_by(RawSignal.created_at.desc()).all()
```

**No new dependency** — `sqlalchemy` already in `requirements.txt`.

---

## TSD-KNW-06: Logging — `ingestion.logging_config` Reuse

**Decision**: Reuse `get_logger()` and `SensitiveDataFilter` from `ingestion.logging_config` (NFR-KNW-OBS-03).

**Pattern**:
```python
from ingestion.logging_config import get_logger
logger = get_logger(__name__)
```

**No new dependency** — reuses UNIT-01 module.

---

## TSD-KNW-07: Webhook Alerting — `AlertWebhookService` Reuse

**Decision**: Reuse `AlertWebhookService` from `ingestion.alert` for indexing failure alerts (NFR-KNW-ALERT-01).

**Pattern**:
```python
from ingestion.alert import AlertWebhookService
alert = AlertWebhookService()
# called after index_for_source() when IndexingResult.failed > 0
alert.notify_stale(source_name=source_name, run_id=str(run_id))
```

**No new dependency** — reuses UNIT-01 module.

---

## Environment Variable Reference — UNIT-03

| Variable | Required | Default | Description |
|---|---|---|---|
| `MILVUS_HOST` | No | `localhost` | Milvus server hostname |
| `MILVUS_PORT` | No | `19530` | Milvus gRPC port |
| `DATABASE_URL` | Yes | — | PostgreSQL connection string (shared) |
| `TRUEFOUNDRY_BASE_URL` | Yes | — | Truefoundry API base URL (embedding calls) |
| `TRUEFOUNDRY_API_KEY` | Yes | — | Truefoundry API key (shared with UNIT-02) |
| `TRUEFOUNDRY_EMBEDDING_MODEL` | No | — | Embedding model name (shared with UNIT-02) |
| `LOG_LEVEL` | No | `INFO` | Logging level |
| `ALERT_WEBHOOK_URL` | No | — | Webhook URL for indexing failure alerts |

---

## New Dependencies

| Package | Version | Justification |
|---|---|---|
| `pymilvus` | `>=2.3.0` | Milvus vector store client (TSD-KNW-01) |

**`requirements.txt` additions from UNIT-03**: `pymilvus>=2.3.0`

All other NFR patterns reuse existing libraries (`tenacity`, `sqlalchemy`, `openai`) or Python stdlib (`logging`).
