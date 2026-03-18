# Code Generation Plan — UNIT-05: Web UI + Admin Dashboard

**Phase**: CONSTRUCTION — Code Generation
**Unit Directory**: `frontend/`
**Stories**: STR-022, STR-023, STR-024, STR-025, STR-028
**Project Type**: Greenfield — Vite + React 18 SPA

---

## Unit Context

| Item | Detail |
|---|---|
| Unit | UNIT-05: Web UI + Admin Dashboard |
| Implementation Order | 5th (depends on UNIT-04 API) |
| Build tool | Vite 5 + React 18 |
| Styling | Tailwind CSS v3 |
| State | useState/useReducer + native fetch |
| Routing | React Router v6 |
| Deployment | Bundled into `product-copilot-api` via multi-stage Docker build |
| Key new file | `docker/Dockerfile.backend` (created here — was missing) |

---

## Story Traceability

| Story | Title | Implemented By |
|---|---|---|
| STR-022 | Web-based chat interface | Steps 5–9 (ChatPage, ChatWindow, ChatInput, MessageBubble, LoadingIndicator) |
| STR-023 | Display citations in readable format | Steps 10–12 (CitationMarker, CitationPanel, FreshnessWarning) |
| STR-024 | View/revisit previous queries in session | Step 9 (MessageBubble history click, ChatPage session state) |
| STR-025 | View ingestion status and data freshness | Steps 14–16 (AdminPage, SourcesTable, RefreshButton) |
| STR-028 | View pipeline health metrics | Step 17 (MetricsDashboard) |

---

## Generation Steps

### Phase A: Project Scaffold

- [x] **Step 1** — Create `frontend/` Vite + React project structure
  - `frontend/package.json` — dependencies: react 18, react-dom, react-router-dom v6, tailwindcss, autoprefixer, postcss; devDeps: vite, @vitejs/plugin-react
  - `frontend/vite.config.js` — @vitejs/plugin-react plugin
  - `frontend/index.html` — root HTML with `<div id="root">`, loads `src/main.jsx`
  - `frontend/tailwind.config.js` — content paths for Tailwind purge
  - `frontend/postcss.config.js` — tailwindcss + autoprefixer plugins
  - `frontend/.env` — `VITE_API_BASE_URL=http://localhost:8000`
  - `frontend/.env.production` — `VITE_API_BASE_URL=` (empty = same origin)
  - `frontend/.gitignore` — node_modules, dist

---

### Phase B: Entry Points

- [x] **Step 2** — Create `frontend/src/main.jsx`
  - ReactDOM.createRoot → renders `<ErrorBoundary><App /></ErrorBoundary>`
  - Imports `./index.css`

- [x] **Step 3** — Create `frontend/src/index.css`
  - Tailwind directives: `@tailwind base; @tailwind components; @tailwind utilities;`

- [x] **Step 4** — Create `frontend/src/App.jsx`
  - BrowserRouter + Routes
  - Top navbar with "Copilot" (/) and "Admin" (/admin) links
  - Route "/" → ChatPage, Route "/admin" → AdminPage
  - data-testid: `app-nav-copilot-link`, `app-nav-admin-link`

---

### Phase C: API Module

- [x] **Step 5** — Create `frontend/src/api.js`
  - `const BASE_URL = import.meta.env.VITE_API_BASE_URL || ''`
  - `fetchWithTimeout(url, options, timeoutMs=35000)` — AbortController pattern (DP-UI-03)
  - `submitQuery(payload)` — POST /query/ with timeout
  - `getSources()` — GET /admin/sources
  - `getMetrics()` — GET /admin/metrics
  - `triggerRefresh(sourceName)` — POST /admin/sources/{name}/refresh
  - `getReviewQueue()` — GET /admin/review-queue
  - `submitOverride(signalId, payload)` — POST /admin/signals/{id}/override
  - All functions: safe error extraction (DP-UI-06) — never propagate raw error objects

---

### Phase D: Shared Components

- [x] **Step 6** — Create `frontend/src/components/shared/ErrorBoundary.jsx`
  - Class component with `getDerivedStateFromError` (DP-UI-04)
  - Fallback: "Something went wrong. Please refresh the page." (no stack traces)

- [x] **Step 7** — Create `frontend/src/components/shared/LoadingIndicator.jsx`
  - Props: `progressVisible: bool`
  - `!progressVisible`: spinner SVG with `role="status"` (DP-UI-07)
  - `progressVisible`: "Synthesizing insights from your data sources…" text
  - data-testid: `loading-spinner`, `loading-progress-message`

- [x] **Step 8** — Create `frontend/src/components/shared/FreshnessWarning.jsx`
  - Props: `warnings: FreshnessWarning[]`
  - Amber banner with warning icon + stale source names (Q8=A)
  - data-testid: `freshness-warning-banner`

---

### Phase E: Chat Components

- [x] **Step 9** — Create `frontend/src/components/Chat/ChatInput.jsx`
  - Props: `value, disabled, onSubmit, onChange`
  - Textarea (max 500 chars), character counter, Enter key submit
  - Submit button disabled when empty or `disabled=true`
  - data-testid: `chat-input-textarea`, `chat-input-submit-button`

- [x] **Step 10** — Create `frontend/src/components/Citations/CitationMarker.jsx`
  - Props: `marker: string`
  - `<sup>` styled superscript span
  - data-testid: `citation-marker`

- [x] **Step 11** — Create `frontend/src/components/Citations/CitationPanel.jsx`
  - Props: `citations: Citation[], sourcesSection: string`
  - "Sources" heading + numbered list
  - Unavailable citations show "(source no longer available)" (BR-UI-C04)
  - data-testid: `citation-panel`, `citation-item-{n}`

- [x] **Step 12** — Create `frontend/src/components/Chat/MessageBubble.jsx`
  - Props: `message: Message`
  - User bubble: right-aligned
  - Assistant bubble: response text with inline CitationMarker components (DP-UI-05),
    FreshnessWarning (if warnings present), CitationPanel (if citations present),
    no-citations warning banner (BR-UI-C02), error state (BR-UI-E02)
  - `renderWithCitations(text, citations)` helper — splits on `[n]` patterns
  - data-testid: `message-bubble-user`, `message-bubble-assistant`, `message-no-citations-warning`, `message-error-text`

- [x] **Step 13** — Create `frontend/src/components/Chat/ChatWindow.jsx`
  - Props: `messages, currentInput, isSubmitting, progressVisible, onSubmit, onInputChange, onHistoryClick`
  - `role="log" aria-live="polite"` on message list (DP-UI-07)
  - Auto-scroll to bottom on new messages via `useRef` + `useEffect`
  - Shows LoadingIndicator when `isSubmitting=true`
  - Renders MessageBubble for each message
  - data-testid: `chat-window-container`, `chat-message-list`

---

### Phase F: Chat Page

- [x] **Step 14** — Create `frontend/src/pages/ChatPage.jsx`
  - Full ChatSession state: `messages, currentInput, isSubmitting, progressVisible`
  - `handleSubmit()`: validate → append user message → POST via submitQuery → append response
  - 5-second progress timer via `useEffect` + `useRef` (DP-UI-01)
  - `handleHistoryClick(text)`: sets currentInput (STR-024)
  - `generateId()`: crypto.randomUUID() for message IDs
  - Renders ChatWindow

---

### Phase G: Admin Components

- [x] **Step 15** — Create `frontend/src/components/Admin/RefreshButton.jsx`
  - Props: `sourceName, isDisabled, disabledReason, onClick`
  - Disabled + tooltip showing reason (Q10=A)
  - data-testid: `refresh-button-{sourceName}`

- [x] **Step 16** — Create `frontend/src/components/Admin/SourcesTable.jsx`
  - Props: `sources, refreshingSource, onRefresh, lastUpdated, error`
  - Table: Source | Last Run | Status | Records | Freshness | Error | Actions
  - FAILED rows: red background (BR-UI-A02)
  - All-healthy green banner (BR-UI-A03)
  - Last-updated footer (BR-UI-A04)
  - Error banner when `error` prop set
  - data-testid: `sources-table`, `sources-table-row-{sourceName}`, `sources-all-healthy-banner`, `sources-last-updated`

- [x] **Step 17** — Create `frontend/src/components/Admin/MetricsDashboard.jsx`
  - Props: `metrics, isLoading, error`
  - Cards: Total Signals, Total Documents, Enrichment Rate, Vector Count, Avg Duration, Failed Sources
  - Enrichment rate colour logic (BR-UI-M01–M03, DP-UI colour classes)
  - Stale metrics banner if > 25h (BR-UI-M04)
  - data-testid: `metrics-dashboard`, `metrics-enrichment-rate`, `metrics-stale-banner`

- [x] **Step 18** — Create `frontend/src/components/Admin/OverrideQueue.jsx`
  - Props: `items, onOverride, error`
  - Table: Signal ID | Source | Label | Confidence | Override
  - Inline dropdown (BUG/ENHANCEMENT/SUPPORT/OTHER) + submit
  - Empty state: "No items in review queue."
  - data-testid: `override-queue-table`, `override-row-{signalId}`, `override-select-{signalId}`, `override-submit-{signalId}`

---

### Phase H: Admin Page

- [x] **Step 19** — Create `frontend/src/pages/AdminPage.jsx`
  - `AdminDashboardState`: sources, metrics, reviewItems, loading flags, errors, refreshingSource, lastUpdated
  - `fetchSources()`, `fetchMetrics()`, `fetchReviewQueue()`, `handleRefresh(sourceName)`, `handleOverride(signalId, newLabel)`
  - 30s auto-poll: `useEffect` + `setInterval` (DP-UI-02)
  - Renders SourcesTable + MetricsDashboard + OverrideQueue

---

### Phase I: Docker + Infrastructure

- [x] **Step 20** — Create `docker/Dockerfile.backend`
  - Multi-stage: Node.js 18 build stage (npm ci + npm run build → frontend/dist/)
  - Python 3.11-slim runtime stage (pip install + COPY all packages + COPY frontend/dist)
  - CMD: uvicorn api.main:app

- [x] **Step 21** — MODIFY `api/main.py`
  - Update `_STATIC_DIR` path from `ui/build` → `frontend/dist`

- [x] **Step 22** — MODIFY `.env.example`
  - Add `VITE_API_BASE_URL=http://localhost:8000` (frontend dev variable)
  - Update `ALLOWED_ORIGINS` to include `http://localhost:5173`

---

### Phase J: Tests

- [x] **Step 23** — Create `frontend/src/__tests__/ChatInput.test.jsx`
  - Renders without crashing
  - Submit disabled when value is empty
  - Submit disabled when `disabled=true`
  - Enter key triggers onSubmit
  - Character counter appears; submit disabled at 501 chars
  - Uses React Testing Library + Vitest

- [x] **Step 24** — Create `frontend/src/__tests__/MessageBubble.test.jsx`
  - User message: renders right-aligned
  - Assistant message: renders response_text
  - No-citations warning shown when citations empty
  - Freshness warning banner shown when warnings present
  - Error state: error text shown, response text not shown

- [x] **Step 25** — Create `frontend/src/__tests__/MetricsDashboard.test.jsx`
  - Enrichment rate ≥ 80% → green class present
  - Enrichment rate 60–79% → yellow class present
  - Enrichment rate < 60% → red class present
  - Stale metrics banner shown when lastIngestionRunAt > 25h
  - Loading skeleton shown when isLoading=true

- [x] **Step 26** — Create `frontend/src/__tests__/SourcesTable.test.jsx`
  - FAILED source row has red styling
  - All-healthy banner shown when no FAILED sources
  - Refresh button disabled when source is running
  - Last-updated timestamp displayed

- [x] **Step 27** — Create `frontend/src/__tests__/api.test.js`
  - submitQuery: returns data on 200; returns error string on non-2xx
  - getSources: returns array on 200; returns error string on non-2xx
  - triggerRefresh: returns result on 202; handles 429 rate limit
  - Uses global `fetch` mock via `vitest`

- [x] **Step 28** — Add Vitest config to `frontend/vite.config.js`; add test script to `package.json`

---

### Phase K: Code Summary

- [x] **Step 29** — Create `aidlc-docs/construction/unit-05-web-ui/code/code-summary.md`

---

## Plan Summary

| Phase | Steps | Description |
|---|---|---|
| A | 1 | Project scaffold (package.json, vite.config, Tailwind, env) |
| B | 2–4 | Entry points (main.jsx, index.css, App.jsx) |
| C | 5 | API module (all fetch functions) |
| D | 6–8 | Shared components (ErrorBoundary, LoadingIndicator, FreshnessWarning) |
| E | 9–13 | Chat components (ChatInput, CitationMarker, CitationPanel, MessageBubble, ChatWindow) |
| F | 14 | Chat page |
| G | 15–18 | Admin components (RefreshButton, SourcesTable, MetricsDashboard, OverrideQueue) |
| H | 19 | Admin page |
| I | 20–22 | Docker + infra (Dockerfile.backend, api/main.py update, .env.example) |
| J | 23–28 | Tests (5 component test files + Vitest config) |
| K | 29 | Code summary |

**Total**: 29 steps
**Stories covered**: STR-022, STR-023, STR-024, STR-025, STR-028
