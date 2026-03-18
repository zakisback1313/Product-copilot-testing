# NFR Requirements — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Performance Requirements

### NFR-KNW-PERF-01: Search Latency Budget
`HybridSearchEngine.search()` has no independent latency SLA — it operates within the overall 30-second query latency budget (Q1=C).
The embedding call, Milvus ANN search, ILIKE SQL search, and RRF fusion collectively must complete before the UNIT-04 QueryOrchestrationService times out the full pipeline.
No sub-step timeout is enforced within `search()` beyond the LLM embedding timeout inherited from `LLMService` (NFR-KNW-PERF-02).

---

### NFR-KNW-PERF-02: Embedding Timeout — 15 Seconds
All calls to `LLMService.get_embedding()` during indexing and search use the **15-second timeout** already configured on the shared `LLMService` client (Q2=A).
No separate timeout is applied for Knowledge Layer embedding calls — the existing `LLMService` timeout (set in UNIT-02, `timeout=15.0`) is inherited.

---

### NFR-KNW-PERF-03: Sequential Indexing
`KnowledgeIndexingService` processes signals and document chunks **sequentially** (Q3=A):
- One embedding call per signal / per document chunk
- No concurrent goroutines or thread pools
- Rationale: PoC simplicity; <20 concurrent users means indexing speed is not critical

---

## Reliability Requirements

### NFR-KNW-REL-01: Milvus Retry on Failure
All Milvus upsert/insert operations are retried up to **3 attempts** with exponential backoff (Q15=B from Functional Design):
- Wait: 2s → 4s → 8s
- Trigger: `MilvusException`, `ConnectionRefusedError`, any OS-level network error
- On exhaustion: write `IndexingStatus(status=FAILED)`, log ERROR, continue to next record

---

### NFR-KNW-REL-02: LLM Embedding Retry During Indexing
Embedding calls during indexing inherit `LLMService`'s existing `@retry` policy (3 attempts, exponential backoff, `reraise=True`).
On exhaustion: the record is marked `IndexingStatus(status=FAILED)` and the indexing pipeline continues to the next record.

---

## Observability Requirements

### NFR-KNW-OBS-01: Indexing Log Events
`KnowledgeIndexingService` emits **run-level log events only** (Q4=A):
- **INFO**: `"Indexing started for source={source_name}"` with record count
- **INFO**: `"Indexing complete for source={source_name}: attempted={n}, indexed={n}, skipped={n}, failed={n}"`
- **ERROR**: per-record failure after retry exhaustion — `"Failed to index record_id={id}: {sanitized_error}"`
- No per-record DEBUG logging of successful indexing

---

### NFR-KNW-OBS-02: Search Timing at DEBUG Level
`HybridSearchEngine.search()` logs elapsed time at **DEBUG level** for each sub-step (Q6=A):
- `"semantic_search elapsed={ms}ms"`
- `"keyword_search elapsed={ms}ms"`
- `"rrf_fusion elapsed={ms}ms"`
- `"total_search elapsed={ms}ms results={n}"`

---

### NFR-KNW-OBS-03: Reuse Shared Logging Config
All Knowledge Layer components reuse `ingestion.logging_config.get_logger()` and `SensitiveDataFilter`:
- `MILVUS_HOST`, `MILVUS_PORT`, `DATABASE_URL` must never appear in log output
- `chunk_text` content must not be logged at INFO or above

---

## Alerting Requirements

### NFR-KNW-ALERT-01: Webhook Alert on Any Indexing Failure
Reuse `AlertWebhookService` from `ingestion.alert` when an indexing run completes with **any FAILED records** (Q5=A):
- **Trigger**: `IndexingResult.failed > 0` after `index_for_source()` completes
- **Destination**: `ALERT_WEBHOOK_URL` env var (shared with UNIT-01/02)
- **Behavior**: best-effort POST, 5s timeout, never raises or blocks

---

## Security Compliance

| Security Rule | Requirement | Status |
|---|---|---|
| SECURITY-12 | `MILVUS_HOST`, `MILVUS_PORT`, `DATABASE_URL` from env vars only — no hardcoding | Enforced |
| SECURITY-03 | `SensitiveDataFilter` applied to all Knowledge Layer log output | Enforced — reuse from `ingestion.logging_config` |
| SECURITY-15 | All Milvus and LLM calls wrapped in explicit exception handling | Enforced — per-record try/except in indexing loop |
| SECURITY-08 | No authentication (PoC exception — internal only) | N/A — no external-facing API in Knowledge Layer |
