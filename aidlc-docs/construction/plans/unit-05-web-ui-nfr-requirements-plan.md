# NFR Requirements Plan — UNIT-05: Web UI + Admin Dashboard

**Unit**: UNIT-05 Web UI + Admin Dashboard
**Stage**: CONSTRUCTION — NFR Requirements
**Generated**: 2026-03-18

---

## Execution Checklist

- [x] Step 1: Analyze functional design artifacts
- [x] Step 2: Create NFR requirements plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=A, Q2=A, Q3=A, Q4=A, Q5=A, Q6=A, Q7=A, Q8=A)
- [x] Step 6: Resolve ambiguities — DONE (none)
- [x] Step 7: Generate `nfr-requirements.md` — DONE
- [x] Step 8: Generate `tech-stack-decisions.md` — DONE
- [x] Step 9: Update aidlc-state.md — DONE
- [x] Step 10: Present completion message — DONE
- [ ] Step 11: Wait for explicit approval

---

## Questions

**Question 1 — Initial page load performance**
What is the target time for the initial page load (first meaningful paint)?

A) **≤ 3 seconds on a typical internal network** — per STR-022 acceptance criteria ("chat input box visible within 3 seconds"). Achieved via production Vite build with code-splitting.
B) No specific target — basic PoC performance is acceptable.

[Answer]: A

---

**Question 2 — API call timeout on the frontend**
If POST /query takes longer than 30 seconds (the API's own timeout), what should the UI do?

A) **Frontend sets a 35-second timeout** — slightly longer than the API's 30s timeout to allow the API's own graceful response to arrive first. On timeout: show error state in the message bubble.
B) **No frontend timeout** — rely entirely on the API-side 30s timeout and its error response.

[Answer]: A

---

**Question 3 — Build output location for production**
Where should the Vite production build be output so it can be served by the FastAPI API container?

A) **`frontend/dist/`** in the repo; copied into the Docker image at build time; served by FastAPI as StaticFiles at `/`. (Already wired in api/main.py: `ui/build` → change to `frontend/dist`.)
B) **Separate nginx container** — serve React build from a dedicated nginx container (separate from the API).

[Answer]: A

---

**Question 4 — Browser support targets**
What browser support is required for the PoC?

A) **Modern evergreen browsers only** (Chrome 90+, Firefox 90+, Safari 15+, Edge 90+). No IE11. Vite's default `esnext` target is acceptable.
B) **Broad support** including older browsers — requires Babel transpilation + polyfills.

[Answer]: A

---

**Question 5 — CORS / API base URL in the frontend**
How should the frontend know the API base URL?

A) **`VITE_API_BASE_URL` environment variable** — set to `http://localhost:8000` for dev, `/` (same origin) for production (since the API serves the build). Injected at build time via Vite's `import.meta.env`.
B) **Hardcoded to `/api`** — always proxied through the same-origin server.

[Answer]: A

---

**Question 6 — Accessibility (a11y) requirements**
What accessibility level is required for the PoC?

A) **Basic ARIA labels on interactive elements** — `aria-label` on icon buttons, `role="status"` on loading indicator, `aria-live="polite"` on the message list for screen readers. No full WCAG 2.1 AA audit required.
B) **No a11y requirements** — pure PoC, skip entirely.

[Answer]: A

---

**Question 7 — Error boundary**
Should a React Error Boundary be added to prevent white-screen crashes?

A) **Yes — top-level ErrorBoundary** — wraps the full app; shows "Something went wrong. Please refresh the page." on unexpected render errors. Does not expose stack traces.
B) No — rely on per-component error state handling only.

[Answer]: A

---

**Question 8 — Frontend security headers**
The API already sets security headers (UNIT-04). Does the frontend itself need any additional security measures?

A) **No additional measures** — HTTP security headers are set by the API's SecurityHeadersMiddleware when serving the static build. Frontend code uses no innerHTML (BR-UI-SEC01). XSS risk is minimal.
B) Add a Content Security Policy meta tag in index.html as defence-in-depth.

[Answer]: A

---
