# Business Rules — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Data Integrity Rules

**BR-001**: `(source_id, source_type)` must be unique in `ingested_signals`. On duplicate: UPSERT (update existing record, preserve `id`).

**BR-002**: `(doc_id, source_type)` must be unique in `ingested_documents`. On duplicate: UPSERT (update content and version).

**BR-003**: `raw_text` and `content_text` must never be NULL or empty string. If source produces empty content, log WARNING and skip the record without writing.

**BR-004**: `content_text` max length is 100,000 characters. Content exceeding this limit is truncated and appended with the marker `[CONTENT TRUNCATED — original length: N chars]`.

**BR-005**: `ingested_at` is always set to the current UTC timestamp at write time — never copied from the source system.

---

## Incremental Fetch Rules

**BR-006**: On each run, fetch `last_run_at` from `SourceFreshness` for the connector's `source_name`. Use this as the `since` parameter (fetch records updated at or after this timestamp).

**BR-007**: If no `SourceFreshness` record exists for a source (first-ever run), fetch ALL available records from the source (full bootstrap).

**BR-008**: `last_run_at` in `SourceFreshness` is updated to the run's `started_at` timestamp only on `SUCCESS` or `PARTIAL` status — never on `FAILED`.

**BR-009**: If a connector run completes with 0 records fetched, this is treated as a normal `SUCCESS` — log as INFO "0 new records for {source_name}", do not treat as an error.

---

## Connector-Specific Rules

**BR-010 (JIRA)**: JIRA queries use JQL `updated >= {since}` for incremental fetch. All pages must be fetched until the API returns an empty page.

**BR-011 (JIRA)**: On HTTP 429 (rate limit): apply exponential backoff — wait `min(2^attempt, 32)` seconds — and retry up to 3 times. After 3 failures, raise `ConnectorError` with `stage='fetch'`.

**BR-012 (Salesforce)**: OAuth2 access tokens are stored in memory only — never written to disk, logs, or the database.

**BR-013 (Salesforce)**: On HTTP 401 during a fetch call: attempt one token refresh and retry the request. If the refresh also fails, raise `ConnectorError` with `stage='connection'`.

**BR-014 (KLAS)**: Web scraping stops paginating when a record's date is earlier than `since` (assumes results are sorted descending by date). If sort order cannot be determined, paginate all pages.

**BR-015 (KLAS)**: If a single verbatim item fails to parse, log WARNING with the item's position and skip it. The run continues — a single parse failure does NOT fail the connector.

**BR-016 (Confluence)**: If the stored `version` of a document equals the API-returned version, skip re-ingestion entirely (no DB write, no API content fetch).

**BR-017 (Google Drive)**: Only files with MIME types `application/vnd.google-apps.document`, `application/vnd.google-apps.presentation`, or `application/pdf` are ingested. All other types are silently skipped (DEBUG log only).

**BR-018 (Google Drive)**: If a file returns HTTP 403 (access denied), log WARNING with the file name and ID, skip the file, and continue processing remaining files. The run status is set to `PARTIAL` (not `FAILED`) if at least one file was successfully ingested.

---

## Freshness and Status Rules

**BR-019**: A run status of `FAILED` means zero records were written. `PARTIAL` means some records written, some skipped/failed. `SUCCESS` means all fetched records were written without errors.

**BR-020**: A source is marked `STALE` in `SourceFreshness` when `last_successful_run_at` is more than 24 hours ago or when the run status is `FAILED`.

**BR-021**: `IngestionRun.error_message` must never contain API credentials, passwords, tokens, or internal stack traces. Errors are summarized as human-readable descriptions of the failure stage.

---

## Orchestration Rules

**BR-022**: Connectors always run sequentially within a pipeline run (not in parallel). If one connector fails, the orchestrator logs the failure and continues to the next connector — it does NOT abort the entire pipeline.

**BR-023**: The enrichment trigger is called only after ALL connectors have completed (success or failure). Only new/updated records from successful connectors are passed to enrichment.

**BR-024**: Manual refresh is rate-limited to 1 trigger per source per 10 minutes. If a refresh is requested within 10 minutes of the last manual run for the same source, return a `RateLimitError` without starting a new run.

**BR-025**: A manual refresh run and a scheduled run for the same source must not execute concurrently. If a run is already in status `RUNNING` for a source, a new trigger (manual or scheduled) for that source is rejected until the current run completes.

---

## Customer Identity Mapping Rules

**BR-026**: The crosswalk file (`ingestion/data/customer_identity_map.csv`) is loaded once at connector startup (not on every run). It is reloaded only on service restart.

**BR-027**: Customer identity matching is attempted in this order: (1) exact match on `sf_account_id`, (2) case-insensitive match on `sf_account_name`. If neither matches, `metadata.jsd_match_status` is set to `unmatched` — the record is still ingested.

**BR-028**: Crosswalk entries with `confidence_score < 0.5` are used for informational purposes only and are flagged in `metadata.jsd_match_confidence = 'low'`.

---

## Security Rules (applicable at ingestion)

**BR-029 (SECURITY-12)**: All connector credentials (`JIRA_API_TOKEN`, `SF_CLIENT_SECRET`, `GOOGLE_SERVICE_ACCOUNT_KEY_PATH`, etc.) are read exclusively from environment variables or a secrets manager — never hardcoded or stored in the database.

**BR-030 (SECURITY-03)**: Log entries must not include credential values, raw API tokens, or any value sourced from secrets. Log entries include source name, run ID, record counts, and error stage descriptions only.

**BR-031 (SECURITY-15)**: Every external API call (JIRA, Salesforce, KLAS, Confluence, Google Drive) is wrapped in explicit error handling. On exception: log the error, update `IngestionRun.status` and `error_message`, and return a `ConnectorError` — never raise an unhandled exception to the caller.
