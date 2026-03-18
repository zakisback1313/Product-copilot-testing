# Domain Entities — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Overview

UNIT-04 owns the API layer domain: query lifecycle, use-case orchestration, and admin operations. The entities below represent the business objects used throughout this unit.

---

## 1. QueryRequest

Represents a user's natural-language query submitted to the Copilot.

```
QueryRequest:
    query           : str              -- raw natural-language query text (1–500 chars, non-blank)
    product_area    : str | None       -- optional product area filter (e.g., "RCM", "Care Management")
    date_range      : DateRange | None -- optional time window for filtering signals/documents
```

### DateRange
```
DateRange:
    start_date : date   -- inclusive start (ISO 8601)
    end_date   : date   -- inclusive end (ISO 8601)
```

---

## 2. QueryResponse

Represents a fully assembled Copilot response returned to the client.

```
QueryResponse:
    response_text        : str                       -- LLM-synthesized narrative with inline [n] markers
    citations            : list[Citation]             -- ordered list of citation objects
    sources_section      : str                       -- formatted "Sources" block for display
    freshness_label      : str                       -- e.g., "Up to date" or "Some sources may be stale"
    freshness_warnings   : list[FreshnessWarning]    -- per-source stale warnings (empty if all fresh)
    use_case             : str                       -- determined use case label (for telemetry/logging)
```

---

## 3. Citation

A single validated source reference included in a response.

```
Citation:
    marker       : str   -- inline marker string, e.g., "[1]"
    source_id    : str   -- original system ID (e.g., "JSD-4821", "KLAS-2025-Q3-001")
    source_type  : str   -- e.g., "JIRA_JSD", "KLAS", "SALESFORCE", "CONFLUENCE", "GOOGLE_DRIVE"
    title        : str   -- human-readable title or summary
    excerpt      : str   -- short excerpt (1–2 sentences) for tooltip/side panel
    url          : str | None   -- source URL if available
    available    : bool  -- False if source was deleted after indexing
```

---

## 4. FreshnessWarning

A staleness alert for a specific data source included in a query response.

```
FreshnessWarning:
    source_name      : str       -- e.g., "JIRA_JSD", "KLAS"
    last_refreshed   : datetime  -- last successful refresh timestamp (UTC)
    staleness_hours  : float     -- hours since last refresh
    warning_message  : str       -- e.g., "KLAS data last updated 2026-03-16 10:00 UTC (26h ago)"
```

---

## 5. UseCaseLabel (Enum)

The four supported query use cases.

```
UseCaseLabel (enum):
    ROADMAP_SYNTHESIS   = "roadmap_synthesis"    -- UC-01
    GAP_DETECTION       = "gap_detection"         -- UC-02
    LOST_DEAL_ANALYSIS  = "lost_deal_analysis"    -- UC-03
    EXECUTIVE_INSIGHTS  = "executive_insights"    -- UC-04
    UNKNOWN             = "unknown"               -- routing could not determine intent
```

---

## 6. IntentClassificationResult

The output of the LLM-based query router.

```
IntentClassificationResult:
    use_case     : UseCaseLabel   -- classified use case
    confidence   : float          -- 0.0–1.0 confidence score from LLM
    reasoning    : str            -- brief explanation from LLM (for debug logging only)
```

---

## 7. SynthesisContext

Structured context package assembled by QueryOrchestrationService before calling LLM synthesis.

```
SynthesisContext:
    query          : str                  -- original query text
    use_case       : UseCaseLabel         -- determined use case
    search_results : list[SearchChunk]    -- retrieved chunks from knowledge service
    prompt_template: str                  -- loaded Jinja2 prompt template (rendered with context)
    filters_applied: FilterSummary        -- product_area, date_range actually applied
```

### SearchChunk
```
SearchChunk:
    chunk_id     : str     -- unique chunk identifier
    source_id    : str     -- source record ID
    source_type  : str     -- source system type
    content      : str     -- chunk text content
    score        : float   -- relevance score (0.0–1.0)
    metadata     : dict    -- enrichment metadata (product_area, classification, sentiment, etc.)
```

---

## 8. AdminSourceStatus

Represents a single configured data source's current state (for admin dashboard).

```
AdminSourceStatus:
    source_name          : str              -- e.g., "JIRA_JSD", "SALESFORCE"
    display_name         : str              -- human-readable label
    last_run_at          : datetime | None  -- last ingestion run start time
    last_run_status      : str             -- "SUCCESS" | "FAILED" | "RUNNING" | "NEVER_RUN"
    last_run_record_count: int             -- records ingested in last run
    freshness_timestamp  : datetime | None -- last successful refresh timestamp
    is_stale             : bool            -- True if freshness > 24 hours
    error_log_available  : bool            -- True if last run failed and log exists
    error_summary        : str | None      -- brief error description (no stack trace)
```

---

## 9. PipelineMetrics

System-wide pipeline health metrics returned by `GET /admin/metrics`.

```
PipelineMetrics:
    total_signals_ingested          : int     -- total signal records in ingested_signals
    total_documents_ingested        : int     -- total document records in ingested_documents
    enrichment_success_rate_pct     : float   -- % of signals successfully enriched (last 7 days)
    milvus_vector_count             : int     -- total vectors in Milvus (signals + documents)
    avg_ingestion_run_duration_sec  : float   -- average run duration in seconds (last 7 days)
    last_ingestion_run_at           : datetime | None
    failed_sources_count            : int     -- sources with FAILED status in last run
    classification_override_count   : int     -- pending overrides in review queue
    per_source_record_counts        : dict[str, int]   -- {source_name: count} for each source
```

---

## 10. RefreshResult

Result of a manual refresh trigger.

```
RefreshResult:
    source_name     : str            -- the source that was triggered
    status          : str            -- "triggered" | "rate_limited" | "already_running"
    triggered_at    : datetime | None
    next_eligible_at: datetime | None -- when next manual trigger is allowed (rate_limited only)
    message         : str            -- human-readable status message
```

---

## 11. ReviewQueueItem

A signal flagged for classification override review.

```
ReviewQueueItem:
    signal_id            : str     -- UUID of the signal
    source_id            : str     -- original system ID (e.g., "JSD-4821")
    source_type          : str
    raw_text             : str     -- signal text content
    current_label        : str     -- current classification label
    confidence_score     : float   -- classifier confidence (triggered review if < 0.7)
    flagged_at           : datetime
    has_human_override   : bool    -- True if already overridden
```

---

## 12. ClassificationOverrideRequest

Input for `POST /admin/signals/{signal_id}/override`.

```
ClassificationOverrideRequest:
    new_label    : str   -- "Bug" | "Enhancement" | "Configuration/Support"
    override_by  : str   -- identifier of the admin user submitting override (e.g., username or email)
    note         : str | None  -- optional rationale note
```

---

## Entity Relationships

```
QueryRequest
    |
    v
IntentClassificationResult  -->  UseCaseLabel
    |
    v
SynthesisContext
    |-- query
    |-- list[SearchChunk]
    |-- prompt_template (Jinja2, per use case)
    |
    v
QueryResponse
    |-- response_text (with inline [n] markers)
    |-- list[Citation]
    |-- list[FreshnessWarning]
    |-- sources_section (formatted string)

Admin domain:
    AdminSourceStatus  (one per configured source)
    PipelineMetrics    (system-wide aggregation)
    RefreshResult      (per-trigger operation)
    ReviewQueueItem    (per low-confidence signal)
    ClassificationOverrideRequest  (input to override)
```
