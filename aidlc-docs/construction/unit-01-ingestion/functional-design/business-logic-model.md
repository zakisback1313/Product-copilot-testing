# Business Logic Model — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## 1. Orchestration Flow (SVC-01: IngestionOrchestrationService)

```
run_all():
    for each connector in [JIRA, Salesforce, KLAS, Confluence, GoogleDrive]:
        run_result = run_connector(connector)
        if run_result.status == SUCCESS or PARTIAL:
            notify EnrichmentService(run_result.new_records)
        else:
            log_failure(connector, run_result)
            mark_stale(connector.source_name)
            continue to next connector  <-- do NOT abort entire pipeline

    write_pipeline_summary(all run_results)
    update SourceFreshness for all completed sources
```

Manual trigger flow:
```
run_source(source_name):
    check is_rate_limited(source_name)  --> if True: return RateLimitError
    connector = get_connector(source_name)
    return run_connector(connector)
```

---

## 2. JIRA Connector Logic

### Fetch Ideas (JIRA IPD)
```
fetch_ideas(since: datetime | None):
    if since is None:
        fetch ALL ideas from configured IPD project
    else:
        fetch ideas where updated >= since (JQL: project=IPD AND updated >= since)
    paginate using startAt/maxResults until all results fetched
    normalize each idea to RawDocument (source_type=JIRA_IPD)
    upsert to ingested_documents by (doc_id, source_type)
```

### Fetch JSD Tickets
```
fetch_jsd_tickets(since: datetime | None):
    if since is None:
        fetch ALL tickets from configured JSD project
    else:
        fetch tickets where updated >= since (JQL: project=JSD AND updated >= since)
    paginate until exhausted
    normalize each ticket to RawSignal (source_type=JIRA_JSD)
    upsert to ingested_signals by (source_id, source_type)
```

### Rate Limit Handling
```
on HTTP 429 response:
    wait = min(2^attempt, 32) seconds  (exponential backoff, cap at 32s)
    retry up to 3 times
    if all retries exhausted: raise ConnectorError with stage='fetch'
```

---

## 3. Salesforce Connector Logic

### Authentication Flow
```
authenticate():
    POST to SF_INSTANCE_URL/services/oauth2/token
        with client_credentials grant
    store access_token + expiry in memory
    on subsequent calls: if token expired, re-authenticate automatically
```

### Fetch Closed-Lost Opportunities
```
fetch_closed_lost_opportunities(since: datetime | None):
    soql = "SELECT Id, Name, StageName, CloseDate, Amount, AccountId,
            Description, LostReason__c, Product__c, CompetitorMentioned__c
            FROM Opportunity
            WHERE StageName = 'Closed Lost'"
    if since:
        soql += f" AND LastModifiedDate >= {since.isoformat()}Z"

    paginate using nextRecordsUrl until all records fetched
    for each record:
        apply_customer_identity_map(record.AccountId, record.AccountName)
        normalize to RawSignal (source_type=SALESFORCE)
    upsert to ingested_signals
```

### Customer Identity Resolution
```
apply_customer_identity_map(sf_account_id, sf_account_name):
    lookup sf_account_id in CustomerIdentityMap (loaded from CSV at startup)
    if found: set metadata.jsd_customer_id = match.jsd_customer_id
    else: try case-insensitive name match on sf_account_name
    if still not found: set metadata.jsd_match_status = 'unmatched'
```

---

## 4. KLAS Connector Logic (Web Scraping)

```
fetch_verbatims(since: datetime | None):
    open HTTP session with configured KLAS_TARGET_URL and credentials
    handle login redirect if required (POST credentials to login form)
    navigate to feedback listing page
    paginate through pages:
        for each verbatim item on page:
            if since is set and item.date < since: stop pagination (assume sorted desc)
            parse: verbatim_id, text, date, customer_name, product_area_hint
            normalize to RawSignal (source_type=KLAS)
    upsert to ingested_signals

on parse error for a single item:
    log WARNING with item context; skip item; continue
on login failure / HTTP error:
    raise ConnectorError with stage='connection'
```

---

## 5. Confluence Connector Logic

```
fetch_pages(since: datetime | None):
    for each target_page_id in configured list:
        GET /wiki/rest/api/content/{page_id}?expand=version,body.storage
        current_version = response.version.number
        stored_version = get_stored_version(doc_id=page_id, source_type=CONFLUENCE)

        if stored_version == current_version:
            skip  <-- no change since last run

        content_text = convert_adf_to_text(response.body.storage.value)
        normalize to RawDocument (source_type=CONFLUENCE)
        upsert to ingested_documents

convert_adf_to_text(adf_content):
    recursively extract text nodes from Atlassian Document Format JSON
    preserve paragraph breaks; strip markup tags
    truncate at 100,000 chars with marker "[CONTENT TRUNCATED]" if exceeded
```

---

## 6. Google Drive Connector Logic

```
SUPPORTED_MIME_TYPES = [
    'application/vnd.google-apps.document',
    'application/vnd.google-apps.presentation',
    'application/pdf'
]

fetch_documents(since: datetime | None):
    for each folder_id in configured folder_ids:
        files = list_files(folder_id)
        for each file in files:
            if file.mimeType not in SUPPORTED_MIME_TYPES:
                skip (log DEBUG)
                continue
            if since and file.modifiedTime < since:
                skip (no change)
                continue
            try:
                content = export_doc(file.id, file.mimeType)
            except PermissionError:
                log WARNING "access denied: {file.name}" -- do NOT fail run
                continue
            normalize to RawDocument (source_type=GOOGLE_DRIVE)
            upsert to ingested_documents

export_doc(file_id, mime_type):
    if mime_type == 'application/vnd.google-apps.document':
        export as text/plain
    elif mime_type == 'application/vnd.google-apps.presentation':
        export as text/plain
    elif mime_type == 'application/pdf':
        download binary; extract text using PDF parser
    truncate at 100,000 chars if exceeded
```

---

## 7. Scheduler Logic (APScheduler)

```
start():
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        func=orchestration_service.run_all,
        trigger='cron',
        hour=INGESTION_SCHEDULE_HOUR,  <-- from env, default 2 (2 AM)
        id='daily_ingestion'
    )
    scheduler.start()

is_rate_limited(source_name):
    last_manual_run = get_last_manual_run_time(source_name)
    if last_manual_run and (now - last_manual_run) < 10 minutes:
        return True
    return False
```

---

## 8. Normalization Contract

All connectors produce records conforming to these schemas before writing to DB:

### RawSignal normalization
```
RawSignal:
    id          = auto UUID
    source_id   = original system ID (string)
    source_type = SourceType enum value
    raw_text    = concatenated text content (title + description where applicable)
    created_at  = original creation timestamp (UTC)
    updated_at  = original update timestamp (UTC)
    ingested_at = now() (UTC)
    is_enriched = False
```

### RawDocument normalization
```
RawDocument:
    id           = auto UUID
    doc_id       = original document ID (string)
    source_type  = SourceType enum value
    title        = document title
    content_text = extracted plain text (max 100,000 chars)
    source_url   = URL to original (where available)
    author       = author/last editor (where available)
    last_modified = original last modified timestamp (UTC)
    version      = version string/number (for skip-if-unchanged)
    metadata     = dict of source-specific extra fields
    ingested_at  = now() (UTC)
    is_indexed   = False
```
