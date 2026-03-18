# Code Summary — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Code Generation (Part 2 Complete)

---

## Stories Implemented

| Story | Title | Status |
|---|---|---|
| STR-022 | Web-based chat interface | DONE |
| STR-023 | Display citations in readable format | DONE |
| STR-024 | View/revisit previous queries in session | DONE |
| STR-025 | View ingestion status and data freshness | DONE |
| STR-028 | View pipeline health metrics | DONE |

---

## Files Created

### Phase A: Project Scaffold

| File | Purpose |
|---|---|
| `frontend/package.json` | NPM manifest — React 18, React Router v6, Tailwind, Vite, Vitest |
| `frontend/vite.config.js` | Vite + Vitest (jsdom) configuration |
| `frontend/index.html` | Root HTML with `<div id="root">` |
| `frontend/tailwind.config.js` | Tailwind purge paths: `./src/**/*.{js,jsx}` |
| `frontend/postcss.config.js` | PostCSS with tailwindcss + autoprefixer |
| `frontend/.env` | `VITE_API_BASE_URL=http://localhost:8000` (dev) |
| `frontend/.env.production` | `VITE_API_BASE_URL=` empty (same origin) |
| `frontend/.gitignore` | Ignores node_modules, dist |

### Phase B: Entry Points

| File | Purpose |
|---|---|
| `frontend/src/main.jsx` | ReactDOM.createRoot wrapped in ErrorBoundary |
| `frontend/src/index.css` | Tailwind directives (@tailwind base/components/utilities) |
| `frontend/src/App.jsx` | BrowserRouter + Routes (/ → ChatPage, /admin → AdminPage) + top navbar |

### Phase C: API Module

| File | Purpose |
|---|---|
| `frontend/src/api.js` | All API calls: `submitQuery`, `getSources`, `getMetrics`, `triggerRefresh`, `getReviewQueue`, `submitOverride`; `fetchWithTimeout` (35s AbortController — DP-UI-03); safe error extraction (DP-UI-06) |

### Phase D: Shared Components

| File | Purpose |
|---|---|
| `frontend/src/components/shared/ErrorBoundary.jsx` | Class component, `getDerivedStateFromError`, no stack traces (DP-UI-04) |
| `frontend/src/components/shared/LoadingIndicator.jsx` | Spinner (`role="status"`) or progress text; props: `progressVisible` |
| `frontend/src/components/shared/FreshnessWarning.jsx` | Amber banner with stale source names (Q8=A, BR-UI-F01) |

### Phase E: Chat Components

| File | Purpose |
|---|---|
| `frontend/src/components/Chat/ChatInput.jsx` | Textarea (500 char limit + counter), Enter-key submit, disabled states |
| `frontend/src/components/Citations/CitationMarker.jsx` | `<sup>` marker for inline `[n]` references |
| `frontend/src/components/Citations/CitationPanel.jsx` | Numbered source list; unavailable = "(source no longer available)" (BR-UI-C04) |
| `frontend/src/components/Chat/MessageBubble.jsx` | User (right-aligned) + assistant bubble; `renderWithCitations()` splits text on `[n]` patterns (DP-UI-05); no-citations warning; error state |
| `frontend/src/components/Chat/ChatWindow.jsx` | `role="log" aria-live="polite"` (DP-UI-07); auto-scroll via useRef/useEffect; renders all messages + LoadingIndicator |

### Phase F: Chat Page

| File | Purpose |
|---|---|
| `frontend/src/pages/ChatPage.jsx` | Full ChatSession state; `handleSubmit` with 5s progress timer (DP-UI-01); `handleHistoryClick` sets input (STR-024); `crypto.randomUUID()` for message IDs |

### Phase G: Admin Components

| File | Purpose |
|---|---|
| `frontend/src/components/Admin/RefreshButton.jsx` | Disabled + tooltip showing reason (Q10=A) |
| `frontend/src/components/Admin/SourcesTable.jsx` | 7-column table; FAILED rows red (BR-UI-A02); all-healthy green banner (BR-UI-A03); last-updated footer (BR-UI-A04) |
| `frontend/src/components/Admin/MetricsDashboard.jsx` | 6 metric cards; enrichment rate colour (BR-UI-M01–M03); stale banner >25h (BR-UI-M04); loading skeleton |
| `frontend/src/components/Admin/OverrideQueue.jsx` | Inline dropdown (BUG/ENHANCEMENT/SUPPORT/OTHER) + submit per row; empty state message |

### Phase H: Admin Page

| File | Purpose |
|---|---|
| `frontend/src/pages/AdminPage.jsx` | AdminDashboardState; `fetchSources/Metrics/ReviewQueue`; `handleRefresh/Override`; 30s auto-poll setInterval (DP-UI-02) |

### Phase I: Docker + Infrastructure

| File | Purpose |
|---|---|
| `docker/Dockerfile.backend` (NEW) | Multi-stage: Node.js 18 builds `frontend/dist/`; Python 3.11-slim runtime copies it; `uvicorn api.main:app` |

### Phase J: Tests

| File | Purpose |
|---|---|
| `frontend/src/__tests__/setup.js` | @testing-library/jest-dom setup |
| `frontend/src/__tests__/ChatInput.test.jsx` | 6 tests: render, disabled states, Enter key, char counter, 501-char limit |
| `frontend/src/__tests__/MessageBubble.test.jsx` | 5 tests: user bubble, response text, no-citations warning, freshness banner, error state |
| `frontend/src/__tests__/MetricsDashboard.test.jsx` | 4 tests: green/yellow/red colour logic, stale banner, loading skeleton |
| `frontend/src/__tests__/SourcesTable.test.jsx` | 5 tests: FAILED row styling, healthy banner, refresh disabled, last-updated |
| `frontend/src/__tests__/api.test.js` | 5 tests: submitQuery 200/500, getSources 200/503, triggerRefresh 202/429 |

---

## Files Modified

| File | Change |
|---|---|
| `api/main.py` | `_STATIC_DIR` path: `ui/build` → `frontend/dist` |
| `.env.example` | Added `VITE_API_BASE_URL=http://localhost:8000`; added `http://localhost:5173` to `ALLOWED_ORIGINS` |

---

## Key Design Decisions

| Decision | Detail |
|---|---|
| No separate frontend container | React build bundled into `product-copilot-api` via multi-stage Docker (Q1=A) |
| No React Query / Zustand | useState/useReducer + native fetch only (Q3=C) |
| AbortController timeout | 35s on POST /query (DP-UI-03) |
| Safe text rendering | `renderWithCitations()` returns component array — no `dangerouslySetInnerHTML` (DP-UI-05, BR-UI-SEC01) |
| 5-second progress timer | `setTimeout` + `useRef` cancel-on-unmount pattern (DP-UI-01) |
| 30-second admin poll | `setInterval` with cleanup in `useEffect` return (DP-UI-02) |
| ARIA live region | `role="log" aria-live="polite"` on message list (DP-UI-07) |

---

## Security Compliance (UNIT-05)

| Rule | Status |
|---|---|
| BR-UI-SEC01 — No innerHTML | Compliant — `renderWithCitations` uses component array |
| BR-UI-SEC02 — No credentials in localStorage | Compliant — no auth storage |
| BR-UI-SEC03 — Errors sanitised | Compliant — `extractErrorMessage()` in api.js |
| SECURITY-15 — No stack traces in UI | Compliant — ErrorBoundary shows generic message only |
