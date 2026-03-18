# Infrastructure Design Plan — UNIT-05: Web UI + Admin Dashboard

**Unit**: UNIT-05 Web UI + Admin Dashboard
**Stage**: CONSTRUCTION — Infrastructure Design
**Generated**: 2026-03-18

---

## Execution Checklist

- [x] Step 1: Analyze functional + NFR design artifacts
- [x] Step 2: Create infrastructure design plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=A — serve from API container; no separate frontend container)
- [x] Step 6: Resolve ambiguities — DONE (none)
- [x] Step 7: Generate `infrastructure-design.md` — DONE
- [x] Step 8: Generate `deployment-architecture.md` — DONE
- [x] Step 9: Update shared-infrastructure.md — N/A (no new shared services)
- [x] Step 10: Update aidlc-state.md — DONE
- [x] Step 11: Present completion message — DONE
- [ ] Step 12: Wait for explicit approval

---

## Questions

**Question 1 — Frontend deployment strategy**
How should the React production build be deployed?

A) **Served by product-copilot-api container** — `npm run build` in a multi-stage Docker build produces `frontend/dist/`; the API's `Dockerfile.backend` copies it and FastAPI serves it as StaticFiles at `/`. No separate frontend container. This is the simplest PoC deployment.
B) **Separate nginx container** — React build served from a dedicated `product-copilot-frontend` nginx container on port 80/3000. Requires a separate service in docker-compose.
C) **Separate Node.js container** — runs `npm run preview` (Vite preview server). Adds Node.js to production image.

[Answer]: A

---
