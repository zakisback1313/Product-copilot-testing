# Business Logic Model — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## 1. End-to-End Query Lifecycle (SVC-04: QueryOrchestrationService)

```
POST /query  (QueryRequest):

    Step 1 — Input Validation
        validate query length (1–500 chars)
        strip leading/trailing whitespace
        reject blank-only input  --> return 400 "Query text is required."

    Step 2 — Intent Classification (QueryRouter)
        call LLM Service: classify_intent(query)
            --> IntentClassificationResult { use_case, confidence, reasoning }
        if use_case == UNKNOWN:
            return 200 { response: "Please clarify: which type of analysis would you like?
                         (roadmap synthesis / gap detection / lost deal analysis / executive insights)",
                         citations: [], sources_section: "", freshness_label: "", use_case: "unknown" }

    Step 3 — Handler Dispatch
        handler = get_handler(use_case)   -- one of four handler classes
        synthesis_context = handler.build_context(query, product_area, date_range)

    Step 4 — Knowledge Retrieval (via HTTP to knowledge service at http://knowledge:8001)
        POST /search  { query, filters: { product_area, date_range, source_types }, top_k: 20 }
        if HTTP 503 (knowledge service unavailable):
            return 200 { response: "Knowledge base temporarily unavailable. Please try again shortly.",
                         citations: [] }
        if search returns 0 results:
            return 200 { response: "No relevant data found for [use case context]. ...", citations: [] }

    Step 5 — Freshness Check (via HTTP to knowledge service)
        GET /freshness  { source_names: [sources in search results] }
        build list[FreshnessWarning] for sources where last_refresh > 24 hours

    Step 6 — LLM Synthesis
        load Jinja2 template for use_case (from llm/prompts/{use_case}.j2)
        render template with: { query, context_chunks (numbered), product_area, date_range }
        call LLM Service: synthesize(rendered_prompt, context_chunks_as_turns)
            -- chat format: system message + N user turns (one per chunk) + synthesis instruction
            -- LLM instructed: only cite from provided [n] numbered context; no external facts
        if LLM unavailable (timeout / API error):
            return 200 { response: "Unable to process your query at this time. Please try again later.",
                         citations: [] }

    Step 7 — Citation Building (via HTTP to knowledge service)
        POST /citations  { search_results, llm_response_text }
        validates all cited source_ids exist in DB
        marks deleted sources as "[Source no longer available]"
        returns list[Citation], sources_section string

    Step 8 — Response Assembly
        build QueryResponse:
            response_text       = LLM synthesis output (with inline [n] markers)
            citations           = validated citation list
            sources_section     = formatted sources block
            freshness_label     = "Up to date" | "Some sources may be stale"
            freshness_warnings  = list of stale source warnings
            use_case            = use_case label

    Step 9 — Return HTTP 200 QueryResponse
```

---

## 2. QueryRouter: LLM-Based Intent Classification

```
classify_intent(query: str) -> IntentClassificationResult:

    prompt = render intent_classification.j2 with:
        query = query
        use_cases = [
            "roadmap_synthesis",   -- "synthesize signals", "what are customers asking", "themes"
            "gap_detection",       -- "planned", "on the roadmap", "gaps", "covered"
            "lost_deal_analysis",  -- "lost deals", "lost accounts", "why did we lose"
            "executive_insights",  -- "executive brief", "investment signals", "risk areas", "QoQ"
        ]

    call LLM Service with single-turn completion (not chat format)
    expected response: { "use_case": "roadmap_synthesis", "confidence": 0.92, "reasoning": "..." }

    parse JSON response
    if confidence < 0.5 or parse fails:
        return IntentClassificationResult(use_case=UNKNOWN, confidence=0.0, reasoning="low confidence")

    log intent classification (DEBUG level): { query_hash, use_case, confidence }
    return IntentClassificationResult
```

---

## 3. Handler Logic per Use Case

### 3a. RoadmapSynthesisHandler (UC-01) — STR-014

```
build_context(query, product_area, date_range):

    source_types = ["JIRA_JSD", "KLAS"]
    filters = SearchFilters(
        product_area   = product_area,
        date_range     = date_range,
        source_types   = source_types,
        exclude_status = ["unclassified"]   -- exclude unclassified signals per STR-014
    )
    return filters, use_case="roadmap_synthesis"

Post-synthesis response enrichment:
    count unclassified signals in product_area + date_range from enrichment_metadata table
    if unclassified_count > 0:
        append footnote to response_text:
            "{unclassified_count} signals excluded pending classification review."
```

### 3b. RoadmapGapDetectionHandler (UC-02) — STR-016, STR-017

```
build_context(query, product_area, date_range):

    source_types = ["JIRA_JSD", "KLAS", "CONFLUENCE", "GOOGLE_DRIVE", "JIRA_IPD"]
    filters = SearchFilters(
        product_area   = product_area,
        date_range     = date_range,
        source_types   = source_types
    )
    return filters, use_case="gap_detection"

LLM synthesis instruction (from gap_detection.j2):
    "You are assessing whether customer demand signals are covered by the roadmap (Jira Ideas).
     For each identified demand:
       - State: COVERED if a Jira Idea in status In Progress/Done covers it.
       - State: PARTIAL GAP if a Jira Idea exists but is in Backlog/To Do.
       - State: FULL GAP if no Jira Idea covers this demand.
     Cite every demand signal and every referenced Jira Idea.
     If the query is ambiguous (no product area specified), ask:
       'Which product area would you like me to analyze for roadmap gaps?'"

STR-017 (show all gaps) response enrichment:
    if query matches "show all gaps" pattern:
        LLM instructed to return ranked list of gap items, ordered by demand signal count
        if gap_count > 10: include note "10 of {gap_count} gaps shown — ask for more to see the rest"
```

### 3c. LostDealAnalysisHandler (UC-03) — STR-018, STR-019

```
build_context(query, product_area, date_range):

    source_types = ["SALESFORCE", "KLAS"]  -- lost deal signals + verbatim evidence
    filters = SearchFilters(
        product_area   = product_area,
        date_range     = date_range,
        source_types   = source_types
    )
    return filters, use_case="lost_deal_analysis"

Pre-synthesis checks:
    count Salesforce deals in product_area + date_range
    if count < 3:
        append disclaimer context to prompt:
            "Only {count} lost deals found. Findings may not be statistically significant."
    if count == 0:
        return early with:
            "Lost deal analysis requires Salesforce data, which is currently unavailable or empty.
             Contact your Data Admin."

STR-019 (trend analysis) detection:
    if query intent suggests trend over time (LLM classifies as trend sub-type):
        instruct LLM to: "Break down drivers by quarter. Flag QoQ increases with '↑ Increasing trend'."
        if a quarter has < 3 deals: mark "Insufficient data ([N] deals)"
```

### 3d. ExecutiveInsightHandler (UC-04) — STR-020, STR-021

```
build_context(query, product_area, date_range):

    source_types = ["JIRA_JSD", "KLAS", "SALESFORCE", "CONFLUENCE", "GOOGLE_DRIVE"]
    -- All sources, equal weight — retrieval determines relevance
    filters = SearchFilters(
        product_area   = product_area,   -- may be None for broad brief
        date_range     = date_range
    )
    return filters, use_case="executive_insights"

LLM synthesis instruction (from executive_insights.j2):
    "Generate a structured executive insight brief with these sections:
       1. Top 3 Risk Areas (ranked by signal frequency + recency)
       2. Key Competitive Pressures (from Salesforce loss reasons + KLAS mentions)
       3. Emerging Investment Signals (from roadmap gaps + Jira Ideas + customer demand volume)
     Each insight must cite at least one source. If a section has no data: state
       'Insufficient data available for this insight.'
     Constraints: only reference indexed, cited content — no external facts or assumptions."

STR-021 (QoQ themes) detection:
    if query involves QoQ comparison:
        instruct LLM to: "Compare theme signal counts this quarter vs. prior quarter.
            Flag themes growing > 25% as 'Rising risk'.
            Flag new themes as 'New theme this quarter'.
            If prior quarter has < 30 days of data: note 'Partial data — trend may not be representative.'"
```

---

## 4. Admin Service Logic (COMP-19)

### 4a. GET /admin/sources

```
get_sources_status() -> list[AdminSourceStatus]:

    sources = CONFIGURED_SOURCES  -- static list: JIRA_JSD, JIRA_IPD, SALESFORCE, KLAS, CONFLUENCE, GDRIVE
    for each source:
        query ingestion_runs for latest run by source_name
        query source_freshness for last_refresh timestamp
        compute is_stale = (now - last_refresh > 24 hours)
        compute error_log_available = (last_run_status == FAILED)
        build AdminSourceStatus
    return sorted list (FAILED sources first, then by freshness ascending)
```

### 4b. POST /admin/sources/{source_name}/refresh

```
trigger_refresh(source_name: str) -> RefreshResult:

    -- Rate limit check (in-memory)
    last_manual = self._manual_trigger_times.get(source_name)
    if last_manual and (now - last_manual) < 10 minutes:
        wait_remaining = 10min - (now - last_manual)
        return RefreshResult(
            status = "rate_limited",
            next_eligible_at = last_manual + 10min,
            message = f"Rate limit exceeded. Please wait {wait_remaining.seconds // 60}m {wait_remaining.seconds % 60}s before retrying."
        )

    -- Check if already running
    latest_run = get_latest_run(source_name)
    if latest_run.status == "RUNNING":
        return RefreshResult(
            status = "already_running",
            message = "A refresh is already in progress for this source."
        )

    -- Trigger via internal call to ingestion scheduler
    POST http://ingestion:8002/trigger/{source_name}   -- internal service call
    self._manual_trigger_times[source_name] = now()
    return RefreshResult(status="triggered", triggered_at=now(), ...)
```

### 4c. GET /admin/metrics

```
get_pipeline_metrics() -> PipelineMetrics:

    total_signals     = SELECT COUNT(*) FROM ingested_signals
    total_docs        = SELECT COUNT(*) FROM ingested_documents
    enrichment_rate   = SELECT (enriched_count / total_count) FROM enrichment_metadata (last 7 days)
    milvus_count      = GET http://knowledge:8001/stats  --> CollectionStats.total_vectors
    avg_run_duration  = SELECT AVG(duration_seconds) FROM ingestion_runs WHERE created_at > (now - 7 days)
    last_run_at       = SELECT MAX(started_at) FROM ingestion_runs
    failed_sources    = SELECT COUNT(DISTINCT source_name) FROM ingestion_runs
                        WHERE status='FAILED' AND started_at = (latest per source)
    override_count    = SELECT COUNT(*) FROM enrichment_metadata
                        WHERE has_human_override=False AND confidence_score < 0.7
    per_source_counts = SELECT source_type, COUNT(*) FROM ingested_signals GROUP BY source_type

    return PipelineMetrics(...)
```

### 4d. GET /admin/review-queue

```
get_review_queue() -> list[ReviewQueueItem]:

    query enrichment_metadata WHERE confidence_score < 0.7 AND has_human_override = False
    ORDER BY flagged_at DESC
    LIMIT 50

    join with ingested_signals to get raw_text, source_id, source_type
    return list[ReviewQueueItem]
```

### 4e. POST /admin/signals/{signal_id}/override

```
submit_override(signal_id: str, request: ClassificationOverrideRequest) -> None:

    fetch signal from ingested_signals -- raise 404 if not found
    validate new_label in ["Bug", "Enhancement", "Configuration/Support"]
    UPDATE enrichment_metadata SET
        classification_label = new_label,
        has_human_override = True,
        override_by = request.override_by,
        override_at = now(),
        override_note = request.note
    WHERE signal_id = signal_id
    return HTTP 204 No Content
```

---

## 5. Ingestion Trigger Proxy

```
POST /ingestion/trigger/{source_name}:

    -- Thin proxy to AdminService.trigger_refresh()
    result = admin_service.trigger_refresh(source_name)
    if result.status == "rate_limited":  return HTTP 429 with result as body
    if result.status == "already_running": return HTTP 409 with result as body
    return HTTP 202 Accepted with result as body
```

---

## 6. FastAPI Application Startup (COMP-17)

```
app = FastAPI(title="Innovaccer Product Copilot API")

Middleware (applied in order, outermost first):
    1. SecurityHeadersMiddleware          -- SECURITY-04: X-Frame-Options, X-Content-Type, HSTS, CSP
    2. StructuredLoggingMiddleware        -- SECURITY-03: log request method, path, status, duration
    3. RequestSizeLimitMiddleware         -- SECURITY-05: max body 1 MB
    4. CORSMiddleware                     -- SECURITY-08: allow_origins = ALLOWED_ORIGINS from env

Global error handler (SECURITY-15):
    @app.exception_handler(Exception)
    async def global_error_handler(request, exc):
        log exc with traceback (server-side, structured log)
        return JSONResponse(status_code=500, content={"error": "An unexpected error occurred."})

Routers:
    app.include_router(query_router,     prefix="/query")
    app.include_router(admin_router,     prefix="/admin")
    app.include_router(ingestion_router, prefix="/ingestion")

Static files (production):
    app.mount("/", StaticFiles(directory="frontend/build", html=True), name="static")

Startup event:
    load_prompt_templates()    -- load all Jinja2 templates from llm/prompts/ into memory
    verify_knowledge_service() -- ping http://knowledge:8001/health; log WARNING if unavailable
```

---

## 7. Prompt Template Loading (Jinja2)

```
PROMPT_TEMPLATES: dict[str, Template] = {}  -- module-level cache

load_prompt_templates():
    for template_file in llm/prompts/*.j2:
        use_case = stem of filename (e.g., "roadmap_synthesis")
        PROMPT_TEMPLATES[use_case] = jinja2.Template(file.read())
    log INFO f"Loaded {len(PROMPT_TEMPLATES)} prompt templates"

get_prompt(use_case: str, context: dict) -> str:
    template = PROMPT_TEMPLATES.get(use_case)
    if not template: raise ValueError(f"No prompt template for use case: {use_case}")
    return template.render(**context)
```
