# Domain Entities — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Frontend Domain Entities

These are client-side data structures. They mirror the API response schemas from UNIT-04 but are adapted for React component state and rendering concerns.

---

### Message

Represents a single turn in the chat conversation (user query or assistant response).

```typescript
{
  id: string,                        // UUID generated client-side
  role: "user" | "assistant",
  text: string,                      // query text or response_text from API
  citations: Citation[],             // [] for user messages
  sourcesSection: string,            // formatted sources text (assistant only)
  freshnessLabel: string,            // "Up to date" | "Some sources may be stale"
  freshnessWarnings: FreshnessWarning[],
  useCase: string,                   // UseCaseLabel from API
  timestamp: Date,
  isLoading: boolean,                // true while awaiting API response
  isError: boolean,                  // true if API call failed
  errorText: string | null,
}
```

---

### ChatSession

In-memory session state. Lost on page reload (STR-024 — no persistence for PoC).

```typescript
{
  messages: Message[],
  currentInput: string,              // value of ChatInput text field
  isSubmitting: boolean,             // true while POST /query in-flight
  progressVisible: boolean,          // true after 5-second timeout fires
}
```

---

### Citation

Matches api/query/schemas.Citation from UNIT-04.

```typescript
{
  marker: string,                    // "[1]", "[2]", etc.
  sourceId: string,
  sourceType: string,
  title: string,
  excerpt: string,
  url: string | null,
  available: boolean,
}
```

---

### FreshnessWarning

Matches api/query/schemas.FreshnessWarning from UNIT-04.

```typescript
{
  sourceName: string,
  lastRefreshed: string | null,      // ISO 8601 string
  stalenessHours: number,
  warningMessage: string,
}
```

---

### SourceStatus

Matches api/admin/schemas.AdminSourceStatus from UNIT-04.

```typescript
{
  sourceName: string,
  displayName: string,
  lastRunAt: string | null,          // ISO 8601
  lastRunStatus: "SUCCESS" | "PARTIAL" | "FAILED" | null,
  lastRunRecordCount: number,
  freshnessTimestamp: string | null,
  isStale: boolean,
  errorLogAvailable: boolean,
  errorSummary: string | null,
}
```

---

### PipelineMetrics

Matches api/admin/schemas.PipelineMetrics from UNIT-04.

```typescript
{
  totalSignalsIngested: number,
  totalDocumentsIngested: number,
  enrichmentSuccessRatePct: number,
  milvusVectorCount: number,
  avgIngestionRunDurationSec: number,
  lastIngestionRunAt: string | null,
  failedSourcesCount: number,
  classificationOverrideCount: number,
  perSourceRecordCounts: Record<string, number>,
  alertLevel: "ok" | "warning" | "critical",
}
```

---

### AdminDashboardState

Local state for the admin page, managed with useState.

```typescript
{
  sources: SourceStatus[],
  metrics: PipelineMetrics | null,
  isLoadingSources: boolean,
  isLoadingMetrics: boolean,
  sourcesError: string | null,
  metricsError: string | null,
  refreshingSource: string | null,   // source_name currently being triggered
  lastUpdated: Date | null,
}
```

---

### RefreshState

Per-source UI state for the Refresh Now button.

```typescript
{
  sourceName: string,
  status: "idle" | "loading" | "success" | "rate_limited" | "already_running" | "error",
  message: string,
  nextEligibleAt: Date | null,
}
```
