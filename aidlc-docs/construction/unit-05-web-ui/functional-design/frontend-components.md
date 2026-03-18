# Frontend Components — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Tech Stack Decisions (Q1–Q7)

| Decision | Choice | Rationale |
|---|---|---|
| Build tool | Vite + React 18 | Fast HMR, ES modules, modern default (Q1=A) |
| Styling | Tailwind CSS v3 | Utility-first, rapid prototyping (Q2=A) |
| State management | useState/useReducer + fetch | Minimal deps, PoC adequate (Q3=C) |
| Routing | React Router v6 | `/` chat, `/admin` dashboard (Q7=A) |
| Citation display | Inline [n] + Sources section below | Simplest readable format (Q4=A) |
| Loading UX | Spinner → 5s progress message | Per STR-022 (Q5=A) |
| Admin refresh | Auto-poll every 30s | Keeps dashboard current (Q6=B) |

---

## Component Hierarchy

```
App.jsx
  └── BrowserRouter
        ├── Route "/" → ChatPage.jsx
        │     └── ChatWindow.jsx
        │           ├── MessageList
        │           │     └── MessageBubble.jsx (×n)
        │           │           ├── FreshnessWarning.jsx (conditional)
        │           │           ├── CitationMarker.jsx (×n, inline in text)
        │           │           └── CitationPanel.jsx (sources section)
        │           ├── LoadingIndicator.jsx (when isSubmitting)
        │           └── ChatInput.jsx
        └── Route "/admin" → AdminPage.jsx
              ├── SourcesTable.jsx
              │     └── RefreshButton.jsx (×6, one per source)
              ├── MetricsDashboard.jsx
              └── OverrideQueue.jsx
```

---

## Component Definitions

---

### App.jsx

**Purpose**: Root component. Sets up React Router and top navigation bar.

**State**: none (stateless shell)

**Props**: none

**Renders**:
- Top navbar with links: "Copilot" → `/`, "Admin" → `/admin`
- `<Routes>` with two routes

**API calls**: none

**data-testid attributes**:
- `app-nav-copilot-link`
- `app-nav-admin-link`

---

### ChatPage.jsx (route: `/`)

**Purpose**: Page-level wrapper for the chat UI.

**State**: Owns full `ChatSession` state:
```
messages: Message[]
currentInput: string
isSubmitting: boolean
progressVisible: boolean
progressTimerId: number | null
```

**Key methods**:
- `handleSubmit()` — validate input, append user message, POST /query, append response
- `handleInputChange(value)` — update currentInput
- `handleHistoryClick(queryText)` — pre-fill currentInput (STR-024)
- `startProgressTimer()` — start 5s timeout; set progressVisible=true on fire
- `clearProgressTimer()` — clear on response received

**API calls**:
- `POST /query` with `{query, product_area: null, date_range: null}`

**data-testid attributes**: delegated to children

---

### ChatWindow.jsx

**Purpose**: Chat window container. Renders scrollable message list + input.

**Props**:
```
messages: Message[]
currentInput: string
isSubmitting: boolean
progressVisible: boolean
onSubmit: () => void
onInputChange: (value: string) => void
onHistoryClick: (queryText: string) => void
```

**Behavior**:
- Auto-scrolls to bottom on new messages
- Shows `LoadingIndicator` when `isSubmitting=true`

**data-testid attributes**:
- `chat-window-container`
- `chat-message-list`

---

### MessageBubble.jsx

**Purpose**: Renders a single user or assistant message.

**Props**:
```
message: Message
```

**Renders**:
- User message: right-aligned bubble with query text
- Assistant message:
  - Response text with inline citation markers rendered as styled `<span>` elements
  - `FreshnessWarning` (if `freshnessWarnings.length > 0`)
  - `CitationPanel` (if `citations.length > 0`)
  - No-citations warning banner (if `citations.length === 0 && role === "assistant" && !isLoading && !isError`)
  - Error state: "Something went wrong. Please try your query again." (if `isError`)

**data-testid attributes**:
- `message-bubble-{role}` (role = "user" or "assistant")
- `message-no-citations-warning`
- `message-error-text`

---

### ChatInput.jsx

**Purpose**: Text input + submit button for query entry.

**Props**:
```
value: string
disabled: boolean
onSubmit: () => void
onChange: (value: string) => void
```

**Behavior**:
- Enter key triggers submit (unless `disabled`)
- Submit button disabled when `value.trim() === ""` or `disabled=true`
- Max 500 characters (BR-Q01 — mirrors API validation)

**data-testid attributes**:
- `chat-input-textarea`
- `chat-input-submit-button`

---

### LoadingIndicator.jsx

**Purpose**: Shows spinner initially, switches to progress message after 5 seconds.

**Props**:
```
progressVisible: boolean
```

**Renders**:
- If `!progressVisible`: animated spinner SVG
- If `progressVisible`: "Synthesizing insights from your data sources…" text

**data-testid attributes**:
- `loading-spinner`
- `loading-progress-message`

---

### FreshnessWarning.jsx

**Purpose**: Amber banner listing stale sources. (Q8=A)

**Props**:
```
warnings: FreshnessWarning[]
```

**Renders**:
- Amber/yellow `div` with warning icon
- "⚠ Some sources may be stale:" followed by comma-separated source names
- Appears above the CitationPanel

**data-testid attributes**:
- `freshness-warning-banner`

---

### CitationMarker.jsx

**Purpose**: Inline `[n]` marker rendered within response text.

**Props**:
```
marker: string   // "[1]", "[2]", etc.
```

**Renders**: Superscript `<sup>` styled span

**data-testid attributes**:
- `citation-marker-{n}`

---

### CitationPanel.jsx

**Purpose**: "Sources" section rendered below each assistant response.

**Props**:
```
citations: Citation[]
sourcesSection: string   // pre-formatted text from API (fallback)
```

**Renders**:
- "Sources" heading
- Numbered list: `[n] source_type | title | excerpt`
- If citation is unavailable (`available=false`): shows "(source no longer available)"

**data-testid attributes**:
- `citation-panel`
- `citation-item-{n}`

---

### AdminPage.jsx (route: `/admin`)

**Purpose**: Admin dashboard page. Owns all admin state and auto-poll logic.

**State**: `AdminDashboardState` (see domain-entities.md)

**Key methods**:
- `fetchSources()` — GET /admin/sources → update sources state
- `fetchMetrics()` — GET /admin/metrics → update metrics state
- `handleRefresh(sourceName)` — POST /admin/sources/{name}/refresh
- `startPolling()` — setInterval 30s calling fetchSources + fetchMetrics
- `stopPolling()` — clearInterval on unmount

**Lifecycle**:
- On mount: `fetchSources()`, `fetchMetrics()`, `startPolling()`
- On unmount: `stopPolling()`

**data-testid attributes**: delegated to children

---

### SourcesTable.jsx

**Purpose**: Table of all configured data sources with health status.

**Props**:
```
sources: SourceStatus[]
refreshingSource: string | null
onRefresh: (sourceName: string) => void
lastUpdated: Date | null
```

**Renders**:
- Column headers: Source | Last Run | Status | Records | Freshness | Error | Actions
- Row per source; FAILED rows highlighted in red
- "All systems healthy" green banner if no FAILED sources
- Last updated timestamp footer
- `RefreshButton` per row

**data-testid attributes**:
- `sources-table`
- `sources-table-row-{sourceName}`
- `sources-all-healthy-banner`
- `sources-last-updated`

---

### RefreshButton.jsx

**Purpose**: "Refresh Now" button with disabled+tooltip logic. (Q10=A)

**Props**:
```
sourceName: string
status: RefreshState
isRunning: boolean
onClick: () => void
```

**Renders**:
- Button: "Refresh Now" — disabled when `status === "loading" | "already_running" | "rate_limited"` or `isRunning`
- `title` attribute (tooltip) shows:
  - "Refresh already in progress." when already_running
  - "Rate limit: try again in Xs." when rate_limited
  - "Refreshing…" when loading

**data-testid attributes**:
- `refresh-button-{sourceName}`

---

### MetricsDashboard.jsx

**Purpose**: Pipeline health metrics view. (STR-028)

**Props**:
```
metrics: PipelineMetrics | null
isLoading: boolean
error: string | null
```

**Renders**:
- Cards: Total Signals | Total Documents | Enrichment Rate | Vector Count | Avg Run Duration | Failed Sources
- Enrichment rate card: yellow background if `< 80%`, red if `< 60%` (per BR-A04)
- Stale metrics banner: "Metrics may be stale — last updated [timestamp]" if `lastIngestionRunAt` is > 25h old
- Loading skeleton while `isLoading`

**data-testid attributes**:
- `metrics-dashboard`
- `metrics-enrichment-rate`
- `metrics-stale-banner`

---

### OverrideQueue.jsx

**Purpose**: Review queue for low-confidence signal classifications. (STR-015 visible in UI)

**Props**:
```
items: ReviewQueueItem[]
onOverride: (signalId: string, newLabel: string) => void
```

**Renders**:
- Table: Signal ID | Source | Current Label | Confidence | Override button
- Inline dropdown to select new label (BUG/ENHANCEMENT/SUPPORT/OTHER)
- "No items in review queue." empty state

**data-testid attributes**:
- `override-queue-table`
- `override-row-{signalId}`
- `override-select-{signalId}`
- `override-submit-{signalId}`

---

## API Integration Points

| Component | Endpoint | Method | Trigger |
|---|---|---|---|
| ChatPage | `/query/` | POST | User submits query |
| AdminPage | `/admin/sources` | GET | Mount + every 30s |
| AdminPage | `/admin/metrics` | GET | Mount + every 30s |
| RefreshButton | `/admin/sources/{name}/refresh` | POST | User clicks button |
| OverrideQueue | `/admin/review-queue` | GET | Admin page mount |
| OverrideQueue | `/admin/signals/{id}/override` | POST | User submits override |
