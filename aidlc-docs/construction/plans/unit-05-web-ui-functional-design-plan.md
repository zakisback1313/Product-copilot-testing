# Functional Design Plan — UNIT-05: Web UI + Admin Dashboard

**Unit**: UNIT-05 Web UI + Admin Dashboard
**Stage**: CONSTRUCTION — Functional Design
**Generated**: 2026-03-18

---

## Execution Checklist

### Planning
- [x] Step 1: Analyze unit context (unit-of-work.md, story map, stories)
- [x] Step 2: Create functional design plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=A Vite+React18, Q2=A Tailwind, Q3=C useState only, Q4=A Sources section, Q5=A spinner→5s msg, Q6=B 30s poll, Q7=A React Router, Q8=A amber banner, Q9=A no-citation banner, Q10=A disable+tooltip)
- [x] Step 6: Resolve ambiguities — DONE (none)

### Generation (after answers)
- [x] Step 7: Generate `frontend-components.md` — DONE
- [x] Step 8: Generate `domain-entities.md` — DONE
- [x] Step 9: Generate `business-logic-model.md` — DONE
- [x] Step 10: Generate `business-rules.md` — DONE
- [x] Step 11: Update aidlc-state.md — DONE
- [x] Step 12: Present completion message — DONE
- [ ] Step 13: Wait for explicit approval

---

## Context

UNIT-05 is the React frontend application. It provides two views:
1. **Chat UI** (COMP-20) — natural-language Copilot interface (STR-022, STR-023, STR-024)
2. **Admin Dashboard** (COMP-22) — source health monitoring + manual refresh (STR-025, STR-028)
3. **Citation Renderer** (COMP-21) — inline markers + source panel (STR-023)

The frontend consumes the UNIT-04 API:
- `POST /query` — submit query, receive QueryResponse
- `GET /admin/sources` — get per-source health status
- `POST /admin/sources/{source_name}/refresh` — trigger manual refresh
- `GET /admin/metrics` — pipeline health metrics

No authentication for PoC (no-auth mode per STR-022 technical notes).

---

## Questions

**Question 1 — Build tooling**
What build tooling should the React app use?

A) **Vite + React 18** — fast dev server, ES modules, modern default for new React projects. Output: static `dist/` directory served by `product-copilot-api` in production.
B) **Create React App (CRA)** — familiar but deprecated upstream; slower dev server; still widely used.
C) **Next.js** — SSR capable but adds significant complexity; overkill for a PoC SPA.

[Answer]: A

---

**Question 2 — Styling approach**
How should the frontend be styled?

A) **Tailwind CSS** — utility-first, rapid prototyping, no custom CSS files needed for basic layout. Requires PostCSS config.
B) **Plain CSS Modules** — zero extra dependencies, scoped styles per component.
C) **Inline styles + minimal CSS** — absolute minimum setup; acceptable for PoC but harder to maintain.

[Answer]: A

---

**Question 3 — API state management**
How should API calls and loading/error state be managed?

A) **TanStack Query (React Query v5)** for server state (GET /admin/* polling + cache) + `useState` for chat history. Best-practice separation of server vs UI state.
B) **Zustand** for global state + `fetch` for all API calls. Simple single-store approach.
C) **useState/useReducer only** — no extra libraries; all API calls with `fetch` inside `useEffect`. Minimal deps, fine for PoC.

[Answer]: C

---

**Question 4 — Citation display mode**
How should inline citations be displayed when clicked or hovered? (STR-023)

A) **Inline markers [n] + expandable Sources section below response** — sources always visible at bottom; clicking a marker scrolls to its source entry. No tooltip required.
B) **Inline markers [n] + hover tooltip** — small tooltip on hover shows title + excerpt. Sources section also below.
C) **Inline markers [n] + side panel** — clicking opens a right-side citation panel with full source details.

[Answer]: A

---

**Question 5 — Loading UX and progress indicator**
STR-022 requires: show a loading indicator immediately; show a progress message after 5 seconds.

A) **Spinner → delayed message** — spinner appears on submit; after 5s a message appears: "Synthesizing insights from your data sources…"; spinner replaced by message text.
B) **Progress bar + immediate message** — a progress bar and message shown immediately on submit.
C) **Typing indicator** — animated "..." bubble (like a chat app) shown immediately; message text appears after 5s.

[Answer]: A

---

**Question 6 — Admin dashboard data refresh**
How should admin dashboard data stay current?

A) **Manual refresh only** — user clicks a "Refresh" button to reload source status / metrics. No background polling.
B) **Auto-poll every 30 seconds** — dashboard data re-fetches automatically every 30s using `setInterval`.
C) **Auto-poll every 60 seconds** — less aggressive; acceptable for PoC monitoring.

[Answer]: B

---

**Question 7 — Routing between Chat and Admin views**
How should the app navigate between the Chat view and Admin Dashboard?

A) **React Router v6** — `/` for Chat, `/admin` for Admin. Client-side routing.
B) **Tab/toggle component** — single-page, no URL routing; switch between views with a top navbar toggle.
C) **Two separate HTML pages** — no SPA routing; simple two-page setup.

[Answer]: A

---

**Question 8 — Freshness warning display**
STR-023 requires: freshness warning appears above the Sources section when present.

A) **Amber banner above Sources section** — `⚠ Some sources may be stale. Check admin dashboard.` for any stale source; list affected source names.
B) **Inline per-source badge** — each citation entry shows a "stale" badge if that specific source is stale.
C) **Toast notification** — floating notification for stale sources, dismissible.

[Answer]: A

---

**Question 9 — No-citations warning**
STR-023 requires: if a response has no citations, show a warning banner.

A) **Banner in response area** — "This response has no citations. Please treat with caution." shown above response text.
B) **Disable / hide responses with no citations** — treat as an error state.
C) **Log warning only, no UI indicator** — omit warning from UI for PoC.

[Answer]: A

---

**Question 10 — Admin refresh button UX**
STR-025 requires the Refresh Now button to be disabled when a run is already in progress or rate-limited.

A) **Disable button + tooltip message** — button disabled; hover shows "Refresh already in progress" or "Rate limit: try again in Xs".
B) **Hide button when disabled** — remove button from DOM when unavailable.
C) **Show button always; display error toast on click if unavailable**.

[Answer]: A

---
