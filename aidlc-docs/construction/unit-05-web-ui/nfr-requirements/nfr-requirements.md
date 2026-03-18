# NFR Requirements — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Performance Requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-UI-P01 | Initial page load (first meaningful paint) ≤ 3 seconds on internal network. | STR-022, Q1=A |
| NFR-UI-P02 | Frontend sets a 35-second timeout on POST /query calls — slightly exceeding the API's 30s budget to allow API error responses to arrive first. | STR-022, Q2=A |
| NFR-UI-P03 | Vite production build with tree-shaking and code-splitting. No unneeded polyfills. | Q4=A |

---

## Availability / Reliability Requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-UI-R01 | A top-level React Error Boundary wraps the entire app. Unexpected render errors display: "Something went wrong. Please refresh the page." — no stack traces. | Q7=A |
| NFR-UI-R02 | Admin dashboard polling continues after transient fetch errors (BR-UI-E05). | STR-025 |
| NFR-UI-R03 | Session state loss on page reload is acceptable (in-memory only for PoC). | STR-024 |

---

## Security Requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-UI-SEC01 | No use of `dangerouslySetInnerHTML` or `innerHTML`. All dynamic content rendered via React's safe text rendering. | BR-UI-SEC01 |
| NFR-UI-SEC02 | Internal error messages (stack traces, API detail objects) MUST NOT be rendered in the UI. Only user-friendly strings. | BR-UI-E01 |
| NFR-UI-SEC03 | Security headers (X-Frame-Options, CSP, etc.) are set by the UNIT-04 API middleware when serving the build. No additional frontend measures. | Q8=A |
| NFR-UI-SEC04 | No authentication layer for PoC (no-auth mode per STR-022). No credentials stored in the frontend. | STR-022 |

---

## Usability Requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-UI-UX01 | Basic ARIA labels on interactive elements: `aria-label` on icon buttons, `role="status"` on loading indicator, `aria-live="polite"` on the message list. | Q6=A |
| NFR-UI-UX02 | Submit button visually disabled (not just HTML disabled) when input is empty or while submitting. | BR-UI-Q03 |
| NFR-UI-UX03 | Chat window auto-scrolls to the most recent message. | STR-022 |

---

## Deployment Requirements

| ID | Requirement | Source |
|---|---|---|
| NFR-UI-D01 | Vite outputs production build to `frontend/dist/`. This directory is copied into the `product-copilot-api` Docker image and served as static files. | Q3=A |
| NFR-UI-D02 | `VITE_API_BASE_URL` environment variable controls the API base URL. Default: `http://localhost:8000` (dev), `/` (prod). | Q5=A |
| NFR-UI-D03 | Browser support: modern evergreen browsers (Chrome 90+, Firefox 90+, Safari 15+, Edge 90+). Vite `esnext` target. No IE11. | Q4=A |
| NFR-UI-D04 | Node.js 18+ required in the Docker build stage for `npm run build`. | Q1=A |
