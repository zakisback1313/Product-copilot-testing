# End-to-End Test Instructions — Innovaccer Product Copilot

**Generated**: 2026-03-18

---

## Purpose

Validate complete user workflows spanning the full stack (browser → React SPA → FastAPI → PostgreSQL/Milvus → LLM).

These tests cover the 5 user stories in UNIT-05:
- STR-022: Web-based chat interface
- STR-023: Citation display
- STR-024: Session history re-use
- STR-025: Ingestion status and data freshness
- STR-028: Pipeline health metrics

---

## Prerequisites

All services running:

```bash
docker compose up -d
curl http://localhost:8000/health
```

Open `http://localhost:8000` in a browser.

---

## Workflow 1: Submit a Query and View Citations (STR-022, STR-023)

**Steps**:
1. Open `http://localhost:8000/`
2. Confirm the chat input textarea is visible (`data-testid="chat-input-textarea"`)
3. Type: `What are the top feature requests from customers this quarter?`
4. Click **Send** or press **Enter**
5. Confirm the user bubble appears on the right side
6. Confirm the assistant bubble appears with `response_text`
7. If citations are returned: confirm `[n]` markers appear inline and the **Sources** section lists numbered entries below the response
8. If no citations: confirm the amber "No sources were found" banner appears

**Expected Result**: Query completes within 30s; response renders without page errors; citations display correctly.

---

## Workflow 2: Re-use Previous Query (STR-024)

**Steps**:
1. Submit any query (e.g. "What gaps exist in our roadmap?")
2. After the response appears, click on the **user bubble** (the blue right-aligned message)
3. Confirm the chat input textarea is populated with the original query text
4. Edit or resubmit the query

**Expected Result**: Clicking the user bubble pre-fills the input field.

---

## Workflow 3: Loading State and Progress Message

**Steps**:
1. Submit a query
2. Immediately confirm the loading spinner (`data-testid="loading-spinner"`) is visible
3. Wait 5 seconds — confirm the spinner is replaced by "Synthesizing insights from your data sources…" (`data-testid="loading-progress-message"`)
4. Wait for the response — confirm loading state disappears

**Expected Result**: Spinner → progress message transition occurs at ~5 seconds.

---

## Workflow 4: Admin — View Source Status (STR-025)

**Steps**:
1. Navigate to `http://localhost:8000/admin`
2. Confirm the **Data Sources** table loads (`data-testid="sources-table"`)
3. Confirm at least one row is visible with Source, Status, Records columns
4. If any source has `FAILED` status: confirm that row has a red background
5. If all sources are healthy: confirm the green "All sources are healthy" banner

**Expected Result**: Admin page loads within 2s; sources table renders correctly.

---

## Workflow 5: Admin — Manual Refresh

**Steps**:
1. On the Admin page, find any source row with status `SUCCESS` or `FAILED`
2. Click the **Refresh** button for that source (`data-testid="refresh-button-{sourceName}"`)
3. Confirm the button becomes disabled during the refresh
4. Immediately click the same Refresh button again
5. Confirm a rate-limit message appears (button should remain disabled or show an error)

**Expected Result**: First refresh triggers; immediate second refresh is blocked by rate limit.

---

## Workflow 6: Admin — Metrics Dashboard (STR-028)

**Steps**:
1. On the Admin page, scroll to the **Pipeline Metrics** section
2. Confirm 6 metric cards are visible: Total Signals, Total Documents, Enrichment Rate, Vector Count, Avg Pipeline Duration, Failed Sources
3. Check **Enrichment Rate** card colour:
   - Green background: rate ≥ 80%
   - Yellow background: rate 60–79%
   - Red background: rate < 60%
4. If last ingestion was > 25 hours ago: confirm the amber stale banner is visible

**Expected Result**: All 6 metric cards render; colour coding matches enrichment rate value.

---

## Workflow 7: Freshness Warning Banner

**Steps**:
1. Submit a query
2. If the response includes freshness warnings (stale sources): confirm the amber banner with source name(s) appears above the citations section
3. Confirm the banner includes the word "stale" or "Data may be stale"

**Expected Result**: Freshness warning banner appears when API returns freshness_warnings in the response.

---

## Workflow 8: Error Handling

**Steps**:
1. Stop the API container temporarily:
   ```bash
   docker compose stop api
   ```
2. Open `http://localhost:8000/` (the SPA will be inaccessible — expected)
3. Restart the API:
   ```bash
   docker compose start api
   ```
4. Submit a query while the LLM service returns an error (simulate by setting an invalid `TRUEFOUNDRY_API_KEY` in `.env`, then `docker compose up -d api`)
5. Confirm an error message appears in the assistant bubble (`data-testid="message-error-text"`)
6. Confirm **no stack trace** or raw exception details appear in the browser

**Expected Result**: Graceful error message shown; no stack traces exposed (SECURITY-15).

---

## Automated E2E (Optional — Playwright)

For automated E2E testing, a Playwright configuration can be added:

```bash
# Install Playwright (optional)
cd frontend
npm install --save-dev @playwright/test
npx playwright install chromium

# Run E2E tests (if test files exist)
npx playwright test
```

> Playwright test files are not generated in this PoC but can be added to `frontend/e2e/` using the `data-testid` attributes already placed on all interactive elements.
