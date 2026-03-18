# Business Rules — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## 1. Query Input Validation (Chat)

| Rule | Description |
|---|---|
| BR-UI-Q01 | Query must not be blank after trimming whitespace. Show inline error: "Please enter a query." |
| BR-UI-Q02 | Query must be ≤ 500 characters. Show inline character counter; disable submit when exceeded. |
| BR-UI-Q03 | Submit button is disabled while `isSubmitting=true`. Prevents duplicate submissions. |
| BR-UI-Q04 | The ChatInput textarea is disabled while `isSubmitting=true`. |

---

## 2. Loading Indicator

| Rule | Description |
|---|---|
| BR-UI-L01 | A loading spinner MUST appear immediately on submit (< 100ms). |
| BR-UI-L02 | After 5 seconds of loading, the spinner MUST be replaced by the progress message: "Synthesizing insights from your data sources…" |
| BR-UI-L03 | The progress timer MUST be cancelled and the indicator hidden when a response is received (success or error). |

---

## 3. Citation Rules

| Rule | Description |
|---|---|
| BR-UI-C01 | Every assistant response MUST render a Sources section if `citations.length > 0`. |
| BR-UI-C02 | If `citations.length === 0` for an assistant response (non-loading, non-error), a warning banner MUST be shown: "This response has no citations. Please treat with caution." |
| BR-UI-C03 | Citations are numbered `[1]`, `[2]`… matching inline markers in response text. |
| BR-UI-C04 | Unavailable citations (`available=false`) show "(source no longer available)" instead of title/excerpt. |

---

## 4. Freshness Warning Rules

| Rule | Description |
|---|---|
| BR-UI-F01 | If `freshnessWarnings.length > 0`, a freshness warning banner MUST appear above the Sources section. |
| BR-UI-F02 | The banner lists all stale source names. |
| BR-UI-F03 | Freshness warnings are scoped to the individual response message — they are not global banners. |

---

## 5. Session History Rules

| Rule | Description |
|---|---|
| BR-UI-S01 | All messages in the current session MUST be visible by scrolling up in the chat window. |
| BR-UI-S02 | Session history is in-memory only. Closing/reloading the browser clears all history. |
| BR-UI-S03 | Clicking a previous user message pre-fills the input box with that message text. |

---

## 6. Admin Dashboard Rules

| Rule | Description |
|---|---|
| BR-UI-A01 | Admin dashboard data MUST auto-refresh every 30 seconds. |
| BR-UI-A02 | Failed source rows (lastRunStatus = "FAILED") MUST be visually highlighted in red. |
| BR-UI-A03 | If all sources are healthy (no FAILED status), a green "All systems healthy" banner MUST be shown. |
| BR-UI-A04 | The last-updated timestamp MUST be displayed at the bottom of the SourcesTable. |
| BR-UI-A05 | Polling MUST stop on component unmount to prevent memory leaks. |

---

## 7. Manual Refresh Rules

| Rule | Description |
|---|---|
| BR-UI-R01 | "Refresh Now" button MUST be disabled (and show a tooltip) when the source is currently running, rate-limited, or the refresh is in-flight. |
| BR-UI-R02 | Rate-limit tooltip MUST include the remaining seconds: "Rate limit: try again in Xs." |
| BR-UI-R03 | After a successful trigger, sources data MUST be re-fetched after a 2-second delay to reflect the new run status. |

---

## 8. Metrics Display Rules

| Rule | Description |
|---|---|
| BR-UI-M01 | Enrichment rate ≥ 80%: displayed with green background. |
| BR-UI-M02 | Enrichment rate 60–79%: displayed with yellow/amber background (warning). |
| BR-UI-M03 | Enrichment rate < 60%: displayed with red background (critical). |
| BR-UI-M04 | If `lastIngestionRunAt` is > 25 hours ago, a stale-metrics banner MUST be displayed. |

---

## 9. Error State Rules

| Rule | Description |
|---|---|
| BR-UI-E01 | API call failures MUST be caught. Internal error details MUST NOT be exposed in the UI. |
| BR-UI-E02 | Query API failure: show "Something went wrong. Please try your query again." in the message bubble. |
| BR-UI-E03 | Admin sources fetch failure: show an error banner in the SourcesTable section. |
| BR-UI-E04 | Admin metrics fetch failure: show an error banner in the MetricsDashboard section. |
| BR-UI-E05 | Polling continues after a fetch error (do not stop the interval on transient errors). |

---

## 10. Security / Display Rules

| Rule | Description |
|---|---|
| BR-UI-SEC01 | Response text is rendered as plain text (no innerHTML / dangerouslySetInnerHTML). Citation markers are injected as React components, not raw HTML. |
| BR-UI-SEC02 | The admin dashboard is accessible at `/admin` with no authentication (PoC no-auth mode). |
| BR-UI-SEC03 | Internal error messages (stack traces, API details) MUST never be displayed in the UI. |
