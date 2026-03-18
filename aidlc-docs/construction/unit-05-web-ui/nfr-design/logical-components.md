# Logical Components — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Component Map

| ID | Component | File | NFR Patterns Applied |
|---|---|---|---|
| LC-UI-01 | ErrorBoundary | `src/components/shared/ErrorBoundary.jsx` | DP-UI-04 |
| LC-UI-02 | App + Router | `src/App.jsx` | — |
| LC-UI-03 | ChatPage | `src/pages/ChatPage.jsx` | DP-UI-01, DP-UI-03, DP-UI-06 |
| LC-UI-04 | ChatWindow | `src/components/Chat/ChatWindow.jsx` | DP-UI-07 |
| LC-UI-05 | ChatInput | `src/components/Chat/ChatInput.jsx` | — |
| LC-UI-06 | MessageBubble | `src/components/Chat/MessageBubble.jsx` | DP-UI-05 |
| LC-UI-07 | LoadingIndicator | `src/components/shared/LoadingIndicator.jsx` | DP-UI-01 |
| LC-UI-08 | FreshnessWarning | `src/components/shared/FreshnessWarning.jsx` | — |
| LC-UI-09 | CitationMarker | `src/components/Citations/CitationMarker.jsx` | DP-UI-05 |
| LC-UI-10 | CitationPanel | `src/components/Citations/CitationPanel.jsx` | DP-UI-05 |
| LC-UI-11 | AdminPage | `src/pages/AdminPage.jsx` | DP-UI-02, DP-UI-06 |
| LC-UI-12 | SourcesTable | `src/components/Admin/SourcesTable.jsx` | — |
| LC-UI-13 | RefreshButton | `src/components/Admin/RefreshButton.jsx` | — |
| LC-UI-14 | MetricsDashboard | `src/components/Admin/MetricsDashboard.jsx` | — |
| LC-UI-15 | OverrideQueue | `src/components/Admin/OverrideQueue.jsx` | DP-UI-06 |
| LC-UI-16 | api.js utility | `src/api.js` | DP-UI-03, DP-UI-06 |

---

## LC-UI-16: api.js — Central API Module

All `fetch` calls go through `src/api.js`. This single file handles:
- Base URL from `import.meta.env.VITE_API_BASE_URL`
- `fetchWithTimeout()` wrapper (DP-UI-03) for POST /query
- JSON serialisation / deserialisation
- Safe error extraction (DP-UI-06)

```javascript
// Exports:
export async function submitQuery(payload)         // POST /query/
export async function getSources()                 // GET /admin/sources
export async function getMetrics()                 // GET /admin/metrics
export async function triggerRefresh(sourceName)   // POST /admin/sources/{name}/refresh
export async function getReviewQueue()             // GET /admin/review-queue
export async function submitOverride(signalId, payload)  // POST /admin/signals/{id}/override
```

---

## Startup Sequence

```
index.html loaded by browser
  ↓
main.jsx:
  ReactDOM.createRoot(document.getElementById('root'))
    .render(<ErrorBoundary><App /></ErrorBoundary>)
  ↓
App.jsx: BrowserRouter + Routes
  ↓
Route "/" → ChatPage.jsx:
  - initialise empty messages[]
  - render ChatWindow with empty state
  ↓
Route "/admin" → AdminPage.jsx:
  - fetchSources(), fetchMetrics(), fetchReviewQueue()
  - start 30s poll interval
```

---

## Failure Handling Matrix

| Scenario | Component | Handling |
|---|---|---|
| POST /query network error | ChatPage | Error message in message bubble (BR-UI-E02) |
| POST /query timeout (35s) | ChatPage via DP-UI-03 | Same as network error |
| POST /query non-2xx | ChatPage | Same as network error |
| GET /admin/sources error | AdminPage | Error banner in SourcesTable section (BR-UI-E03) |
| GET /admin/metrics error | AdminPage | Error banner in MetricsDashboard section (BR-UI-E04) |
| POST /admin/refresh 429 | RefreshButton | Disable button, tooltip with remaining seconds |
| POST /admin/refresh error | RefreshButton | Error message in source row |
| POST /admin/override 422 | OverrideQueue | Inline validation error on row |
| Render crash (any component) | ErrorBoundary | "Something went wrong. Please refresh the page." |
