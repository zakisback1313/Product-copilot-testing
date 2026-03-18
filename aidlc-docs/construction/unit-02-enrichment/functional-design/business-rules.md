# Business Rules — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Trigger Rules

**BR-ENC-001**: `EnrichmentService.enrich_signals()` is called by `IngestionOrchestrationService` immediately after each connector run that returns `status=SUCCESS` or `PARTIAL` and has at least one `new_record_ids` entry. If `new_record_ids` is empty, enrichment is NOT triggered.

**BR-ENC-002**: Enrichment only applies to `RawSignal` records (JIRA JSD, KLAS, Salesforce). `RawDocument` records (Confluence, Google Drive, JIRA IPD) are NOT enriched in UNIT-02 — they are indexed directly by UNIT-03.

**BR-ENC-003**: If `EnrichmentService` is unavailable when called (e.g., LLM service is down), `IngestionOrchestrationService` logs a WARNING and continues. Unenriched signals (`is_enriched=False`) remain in the queue and will be picked up on the next enrichment trigger.

---

## Per-Signal Processing Rules

**BR-ENC-004**: Each signal is processed one at a time (Q2=A). Enrichment steps run sequentially in this fixed order: classification → product mapping → theme clustering → persona extraction → sentiment analysis. The order must not change.

**BR-ENC-005**: After all 5 enrichment steps are attempted for a signal (regardless of step outcome), `RawSignal.is_enriched` is set to `True` and an `EnrichmentStatus` record is written. `is_enriched=True` does NOT mean all steps succeeded — it means enrichment was attempted.

**BR-ENC-006**: If a signal already has `is_enriched=True`, it is skipped in subsequent enrichment runs UNLESS it is explicitly re-queued for re-enrichment (e.g., after an admin override per STR-015).

**BR-ENC-007**: Each enrichment step result is written to its own table immediately after the step completes — not buffered until the end of signal processing. If the process crashes mid-signal, partial results are preserved.

---

## Partial Enrichment Rules (Q5=B)

**BR-ENC-008**: If an enrichment step raises any exception, the exception is caught, logged at WARNING level, and recorded in `EnrichmentStatus.failed_steps`. The pipeline continues to the next step.

**BR-ENC-009**: A signal's `EnrichmentStatus.overall_status` is set as follows:
- `COMPLETE` — all 5 steps succeeded
- `PARTIAL` — at least 1 step succeeded AND at least 1 step failed
- `FAILED` — all 5 steps failed

**BR-ENC-010**: `EnrichmentStatus.failed_steps` must not contain LLM API keys, credentials, or stack traces. Only the step name and a sanitized error description (e.g., `"LLM timeout"`, `"Unexpected response format"`) are stored.

---

## Classification Rules (COMP-07)

**BR-ENC-011**: Valid classification labels are: `BUG`, `ENHANCEMENT`, `SUPPORT`, `OTHER`. If the LLM returns a value not in this set, default to `OTHER` and set `confidence_score=0.0`.

**BR-ENC-012 (STR-015 — Admin Override)**: A human-verified classification override (`confidence_score=1.0`) must never be overwritten by an automated re-classification run. The presence of a `SignalClassification` record with `confidence_score=1.0` and `is_human_override=True` blocks LLM re-classification for that signal.

---

## Product Mapping Rules (COMP-08)

**BR-ENC-013**: `PRODUCT_AREAS` environment variable must be set and non-empty. If missing or empty, `ProductMapper` raises `ConfigurationError` at startup — the service does not start.

**BR-ENC-014**: If the LLM returns a product area string not in the `PRODUCT_AREAS` list (case-insensitive match), the closest match by string similarity is used. If no match exceeds 80% similarity, `product_area` is set to `"OTHER"`.

---

## Theme Clustering Rules (COMP-09)

**BR-ENC-015**: Cosine distance threshold for cluster assignment is read from `THEME_CLUSTER_DISTANCE_THRESHOLD` env var (float, default `0.3`). Signals with cosine distance > threshold to all existing centroids result in a new cluster being created.

**BR-ENC-016**: Centroid updates use an online running mean: `new_centroid = (old_centroid × n + new_embedding) / (n + 1)`. This ensures the centroid is never stale for clusters receiving incremental signals.

**BR-ENC-017**: Newly created clusters receive a placeholder label `"Theme-{6-char-hex}"`. Meaningful labels are assigned by the `label_unlabeled_clusters()` job, which runs as part of the enrichment run after per-signal processing completes.

**BR-ENC-018**: Theme clustering requires the LLM embedding endpoint. If `get_embedding()` fails for a signal, the theme clustering step is skipped (per BR-ENC-008) — the signal is NOT blocked from other enrichment steps.

---

## Persona Extraction Rules (COMP-10)

**BR-ENC-019**: If no personas are found in a signal, `SignalPersonaExtraction.personas` is stored as an empty list `[]`. A signal without personas is still considered successfully persona-extracted.

**BR-ENC-020**: Extracted persona strings are stored as-is (not normalized to a fixed taxonomy). Downstream queries use fuzzy matching or LLM synthesis to aggregate.

---

## Sentiment Rules (COMP-11)

**BR-ENC-021**: `sentiment_score` must be in the range [-1.0, 1.0]. If the LLM returns a value outside this range, it is clamped. If parsing fails, `sentiment_score` defaults to `0.0` and `sentiment_label` defaults to `NEUTRAL`.

---

## Enrichment Run Rules

**BR-ENC-022**: `EnrichmentRun.status` is set to `RUNNING` at run start and updated on completion. If the process crashes without completing, the run remains `RUNNING` indefinitely — there is no automatic timeout recovery for PoC. A new run triggered later processes any remaining `is_enriched=False` signals.

**BR-ENC-023**: Multiple `EnrichmentRun` records may exist for the same signals if enrichment is retried. Each run is an independent audit record.

---

## Security Rules

**BR-ENC-024 (SECURITY-12)**: `TRUEFOUNDRY_API_KEY`, `TRUEFOUNDRY_BASE_URL`, and `PRODUCT_AREAS` are read exclusively from environment variables. They must not be hardcoded or stored in the database.

**BR-ENC-025 (SECURITY-03)**: LLM prompts sent to Truefoundry API must not include `raw_text` content from signals that contains credentials or tokens. The `SensitiveDataFilter` from `ingestion.logging_config` must be reused (or an equivalent) for any enrichment log messages.

**BR-ENC-026 (SECURITY-15)**: All LLM API calls are wrapped in explicit exception handling. On exception: log the failure (sanitized), mark the enrichment step as failed in `EnrichmentStatus.failed_steps`, and continue — never raise unhandled exceptions to the caller.
