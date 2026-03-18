# NFR Design Patterns — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## DP-KNW-01: Module-Level Milvus Connection (Q1=B)

**Requirement**: TSD-KNW-01 — `pymilvus connections.connect()`.
**Decision**: `connections.connect()` is called **once** at module level inside `knowledge/indexing_service.py` when `KnowledgeIndexingService` is first instantiated. All `Collection` objects within `MilvusIndexer` use the default connection alias — no per-instance reconnect.

```python
# knowledge/indexing_service.py

from pymilvus import connections

class KnowledgeIndexingService:
    def __init__(self, engine):
        connections.connect(
            alias="default",
            host=os.environ.get("MILVUS_HOST", "localhost"),
            port=int(os.environ.get("MILVUS_PORT", 19530)),
        )
        self.milvus = MilvusIndexer()          # uses "default" alias
        self.llm    = LLMService()             # shared client
        self.engine = engine
        self.alert  = AlertWebhookService()
        self.logger = get_logger(__name__)
```

**Rationale**: One connection for the lifetime of the service. All `Collection` API calls on `MilvusIndexer` share this connection via the `"default"` alias automatically.

---

## DP-KNW-02: Per-Record DB Session for IndexingStatus (Q2=A)

**Requirement**: NFR-KNW-REL-01 — Milvus retry; IndexingStatus written per record.
**Decision**: One SQLAlchemy session opened and committed **per record** during the indexing loop.

```python
# knowledge/indexing_service.py

def _index_single_signal(self, signal: RawSignal) -> str:
    """Returns 'indexed', 'skipped', or 'failed'."""
    with Session(self.engine) as session:
        # Check skip policy (BR-KNW-001)
        existing = session.get(IndexingStatus, (signal.id, RecordType.SIGNAL))
        if existing and existing.status == IndexingStatusEnum.INDEXED:
            return "skipped"

        try:
            embedding = self.llm.get_embedding(signal.raw_text)  # 15s timeout, 3-retry
            self._upsert_with_retry(                              # Milvus 3-retry
                collection_name="signals_index",
                record=_build_signal_record(signal, embedding),
            )
            milvus_pk = ...  # captured from insert result
            session.merge(IndexingStatus(
                id=uuid4(), record_id=signal.id,
                record_type=RecordType.SIGNAL,
                status=IndexingStatusEnum.INDEXED,
                milvus_pk=milvus_pk,
                indexed_at=datetime.utcnow(),
                attempt_count=1,
            ))
            session.commit()
            return "indexed"

        except Exception as exc:
            session.merge(IndexingStatus(
                id=uuid4(), record_id=signal.id,
                record_type=RecordType.SIGNAL,
                status=IndexingStatusEnum.FAILED,
                error_message=sanitize_error(exc),
                attempt_count=1,
            ))
            session.commit()
            self.logger.error("Failed to index signal %s: %s", signal.id, sanitize_error(exc))
            return "failed"
```

**Rationale**: Isolates each record's DB write — a failure on record N does not roll back records 1..N-1. Consistent with UNIT-01 connector per-batch commit pattern.

---

## DP-KNW-03: Milvus Upsert Retry (NFR-KNW-REL-01)

**Requirement**: 3 retries, exponential backoff 2s/4s/8s on Milvus failures.
**Decision**: `_upsert_with_retry()` shared helper on `MilvusIndexer`, decorated with `@retry`.

```python
# knowledge/indexer.py

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from pymilvus.exceptions import MilvusException

class MilvusIndexer:

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=8),
        retry=retry_if_exception_type((MilvusException, ConnectionRefusedError, OSError)),
        reraise=True,
    )
    def _upsert_with_retry(self, collection_name: str, record: dict) -> int:
        """Insert one record into Milvus. Returns the assigned primary key."""
        col = Collection(collection_name)
        result = col.insert([record])
        col.flush()
        return result.primary_keys[0]
```

On retry exhaustion: `reraise=True` propagates the exception to `_index_single_signal()` → caught by per-record try/except (DP-KNW-02) → `IndexingStatus` written as FAILED.

---

## DP-KNW-04: Per-Record Exception Isolation in Indexing Loop

**Requirement**: NFR-KNW-REL-01 — Milvus failure must not halt the entire run.
**Decision**: Each call to `_index_single_signal()` or `_index_single_chunk()` is wrapped in `try/except` inside the main loop.

```python
# knowledge/indexing_service.py

def index_for_source(self, source_name: str) -> IndexingResult:
    signals = self._fetch_signals(source_name)
    attempted = indexed = skipped = failed = 0

    for signal in signals:
        attempted += 1
        try:
            outcome = self._index_single_signal(signal)
            if outcome == "indexed":  indexed += 1
            elif outcome == "skipped": skipped += 1
            else:                      failed  += 1
        except Exception as exc:
            # Should not reach here — _index_single_signal handles its own exceptions
            # Defensive catch to guarantee loop continues
            failed += 1
            self.logger.error("Unexpected error indexing signal %s: %s", signal.id, sanitize_error(exc))

    result = IndexingResult(attempted=attempted, indexed=indexed, skipped=skipped, failed=failed)
    self.logger.info("Indexing complete source=%s: %s", source_name, result)

    if result.failed > 0:
        self.alert.notify_stale(source_name=source_name, run_id=str(uuid4()))

    return result
```

---

## DP-KNW-05: Freshness Tracking Owned by UNIT-01 (Q3=A)

**Requirement**: STR-012 — freshness indicators on Copilot responses.
**Decision**: `FreshnessTracker.record_refresh()` is **called exclusively by `IngestionOrchestrationService`** (UNIT-01) after each connector run. `KnowledgeIndexingService` does not update freshness.

**Rationale**: Freshness reflects when data was **ingested**, not when it was indexed. A manual re-index of already-ingested data does not change data currency. UNIT-03 provides `get_freshness()` and `get_all_freshness()` for read-only consumption by UNIT-04.

```python
# UNIT-01: ingestion/orchestration_service.py
# (existing, receives FreshnessTracker in __init__)

# After each successful connector run:
self.freshness_tracker.record_refresh(
    source_name=source_name,
    timestamp=datetime.utcnow(),
    record_count=len(new_records),
    triggered_by=FreshnessTrigger.SCHEDULED,
)
```

---

## DP-KNW-06: Search Timing via `time.perf_counter()` at DEBUG

**Requirement**: NFR-KNW-OBS-02 — log elapsed time per search sub-step at DEBUG.
**Decision**: Use `time.perf_counter()` to bracket each sub-step in `HybridSearchEngine.search()`.

```python
# knowledge/search.py

import time

def search(self, query: str, filters: SearchFilters, top_k: int = 20) -> list[SearchResult]:
    t0 = time.perf_counter()

    embedding = self.llm.get_embedding(query)

    t1 = time.perf_counter()
    semantic  = self.semantic_search(embedding, filters, top_k)
    t2 = time.perf_counter()
    keyword   = self.keyword_search(query, filters, top_k)
    t3 = time.perf_counter()
    results   = self.fuse_results(semantic, keyword)
    t4 = time.perf_counter()

    self.logger.debug(
        "search timing embed=%.0fms semantic=%.0fms keyword=%.0fms rrf=%.0fms total=%.0fms results=%d",
        (t1-t0)*1000, (t2-t1)*1000, (t3-t2)*1000, (t4-t3)*1000, (t4-t0)*1000, len(results),
    )

    if not results:
        raise NoResultsFoundError(f"No results found for query: {query!r}")

    return results[:top_k]
```

---

## DP-KNW-07: Sensitive Data Redaction (Reuse from UNIT-01)

**Requirement**: NFR-KNW-OBS-03, SECURITY-03 — `SensitiveDataFilter` on all log output.
**Decision**: Import and reuse `get_logger()` from `ingestion.logging_config` in all Knowledge Layer modules.

```python
from ingestion.logging_config import get_logger
logger = get_logger(__name__)
```

`MILVUS_HOST`, `MILVUS_PORT`, `DATABASE_URL`, and `chunk_text` content must never appear in log output at INFO or above.

---

## DP-KNW-08: Sanitize Error Helper (Reuse Pattern from UNIT-02)

**Requirement**: SECURITY-15 — no stack traces or sensitive data in logged errors.
**Decision**: Reuse `sanitize_error()` from `enrichment.db_utils` (or re-implement in `knowledge/utils.py` if decoupling preferred).

```python
# knowledge/utils.py

def sanitize_error(exc: Exception) -> str:
    """Return '{ExcType}: {first 200 chars of message}'. No stack trace."""
    return f"{type(exc).__name__}: {str(exc)[:200]}"
```
