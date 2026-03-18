# Business Logic Model — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## 1. Chat Query Submission Flow (STR-022)

```
User types query → ChatInput.onChange → ChatPage.currentInput update
  ↓
User presses Enter / clicks Submit
  ↓
ChatPage.handleSubmit():
  1. Validate: query.trim() length 1–500 (client-side mirror of BR-Q01)
     → If invalid: show inline validation message; do not submit
  2. Append user Message to messages[] (role="user", text=query)
  3. Append placeholder assistant Message (isLoading=true)
  4. Set isSubmitting=true
  5. Start 5-second progress timer (startProgressTimer)
  6. POST /query { query } → await response
  7. On success:
       a. clearProgressTimer()
       b. Update placeholder message: isLoading=false, text=response.response_text,
          citations=response.citations, freshnessLabel=response.freshness_label,
          freshnessWarnings=response.freshness_warnings, useCase=response.use_case
       c. Set isSubmitting=false
  8. On error:
       a. clearProgressTimer()
       b. Update placeholder message: isLoading=false, isError=true,
          errorText="Something went wrong. Please try your query again."
       c. Set isSubmitting=false
```

---

## 2. 5-Second Progress Indicator (STR-022)

```
startProgressTimer():
  progressTimerId = setTimeout(() => {
    setProgressVisible(true)
  }, 5000)

clearProgressTimer():
  clearTimeout(progressTimerId)
  setProgressVisible(false)
  progressTimerId = null
```

LoadingIndicator renders:
- `!progressVisible` → spinner
- `progressVisible` → "Synthesizing insights from your data sources…"

---

## 3. Session History (STR-024)

Session history is the `messages[]` array in ChatPage state.

**Persistence**: in-memory only; lost on page reload (PoC requirement per STR-024).

**History click**: Clicking a previous user message calls `handleHistoryClick(message.text)` which sets `currentInput` to that message text. User can edit and re-submit.

**Scroll behaviour**: ChatWindow auto-scrolls to the bottom when `messages[]` length increases.

---

## 4. Citation Rendering (STR-023)

After receiving a response with `citations[]`:

```
renderResponseText(text, citations):
  For each citation in citations:
    Replace occurrences of citation.marker ("[1]", "[2]", etc.)
    in text with <CitationMarker marker="[n]" />
  Return rendered React nodes

CitationPanel renders:
  "Sources" heading
  For each citation:
    "[n] source_type | title"
    excerpt (if non-empty)
    "(source no longer available)" if citation.available === false
```

**No-citations warning** (STR-023):
```
if (role === "assistant" && !isLoading && !isError && citations.length === 0):
  render "This response has no citations. Please treat with caution."
```

---

## 5. Freshness Warning (STR-023, Q8=A)

```
if (freshnessWarnings.length > 0):
  render FreshnessWarning component ABOVE CitationPanel
  Content: "⚠ Some sources may be stale: [source1, source2]"
```

---

## 6. Admin Dashboard Load + Auto-Poll (STR-025, STR-028)

```
AdminPage.mount():
  fetchSources()       // GET /admin/sources
  fetchMetrics()       // GET /admin/metrics
  fetchReviewQueue()   // GET /admin/review-queue
  pollIntervalId = setInterval(() => {
    fetchSources()
    fetchMetrics()
  }, 30_000)

AdminPage.unmount():
  clearInterval(pollIntervalId)
```

Error handling for fetch calls:
- On network error or non-2xx: set sourcesError / metricsError string
- Display error banner in the relevant section
- Continue polling on error (do not stop interval)

---

## 7. Manual Refresh Flow (STR-025, STR-026)

```
RefreshButton.onClick(sourceName):
  1. Set refreshingSource = sourceName
  2. POST /admin/sources/{sourceName}/refresh
  3. On 202 (triggered or already_running):
       Update RefreshState for that source
       If status="triggered": re-fetch sources after 2s (data will update)
  4. On 429 (rate_limited):
       Show tooltip: "Rate limit: try again in Xs"
       Parse next_eligible_at from error response
  5. On error:
       Show error message in source row
  6. Clear refreshingSource
```

**Button disabled conditions**:
- `refreshingSource === sourceName` (currently loading)
- `source.lastRunStatus === "RUNNING"` (run already in progress)
- `refreshState.status === "rate_limited"` (within cooldown window)

---

## 8. Enrichment Rate Colour Logic (STR-028, BR-A04)

```
function getEnrichmentRateStyle(rate: number):
  if rate < 60: return "bg-red-100 text-red-800"    // critical
  if rate < 80: return "bg-yellow-100 text-yellow-800" // warning
  return "bg-green-100 text-green-800"               // ok
```

---

## 9. Stale Metrics Banner (STR-028)

```
if metrics.lastIngestionRunAt exists:
  ageHours = (now - Date.parse(lastIngestionRunAt)) / 3_600_000
  if ageHours > 25:
    render "Metrics may be stale — last updated [lastIngestionRunAt formatted]"
```

---

## 10. Classification Override Flow (STR-015 Admin UI)

```
OverrideQueue row:
  User selects new label from dropdown
  Clicks "Override" button
  → POST /admin/signals/{signalId}/override {new_label, override_by: "admin"}
  On 204: remove item from queue display (optimistic update)
  On 422: show inline validation error
  On 404: show "Signal not found" error
```
