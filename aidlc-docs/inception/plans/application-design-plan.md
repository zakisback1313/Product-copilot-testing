# Application Design Plan — Innovaccer Product Copilot

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
If no option matches, choose the last option (Other) and describe your preference.
Let me know when you're done.

---

## Section 1: Ingestion Architecture

## Question 1
How should data source connectors be structured?

A) Pluggable adapter pattern — one ingestion service with a common interface; each source is an adapter class (easy to add new sources without changing the core)
B) Separate connector scripts per source — independent Python scripts per data source, triggered by a scheduler
C) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Question 2
What task scheduling/orchestration approach should drive the daily ingestion pipeline?

A) APScheduler (in-process Python scheduler — simple, no extra infrastructure)
B) Celery + Redis (task queue — reliable, supports retries and distributed workers)
C) Simple cron job (OS-level cron triggering Python scripts — minimal complexity)
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 2: Vector Store

## Question 3
Which vector store should be used? (This finalizes the choice from requirements)

A) pgvector — embedded in PostgreSQL; simpler stack, single database for both relational and vector data
B) Milvus — standalone open-source vector DB; more scalable, separate service to manage
C) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 3: Backend API

## Question 4
How should the backend API be structured?

A) Single FastAPI monolith — all API routes (query, admin, ingestion trigger) in one application
B) Two services — Query API (user-facing) and Admin/Ingestion API (internal) as separate FastAPI apps
C) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 4: Frontend

## Question 5
What frontend framework/approach should be used for the web chat UI?

A) React (most common, rich ecosystem, good for chat interfaces)
B) Vue.js (lighter weight alternative to React)
C) Plain HTML + JavaScript + Fetch API (minimal — no framework, fastest to build for PoC)
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Application Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze context (requirements.md + stories.md)
- [x] Step 2: Create design plan (this document)
- [x] Step 3: Include mandatory artifacts (components.md, component-methods.md, services.md, component-dependency.md, application-design.md)
- [x] Step 4: Generate context-appropriate questions (above — 5 key architecture decisions)
- [x] Step 5: Store application design plan (this file)
- [x] Step 6: Request user input
- [x] Step 7: Collect answers — DONE (2026-03-18)
- [x] Step 8: Analyze answers for ambiguities — DONE (no ambiguities)
- [x] Step 9: Follow-up questions if needed — N/A

### Generation (after answers received)
- [x] Step 10a: Generate `aidlc-docs/inception/application-design/components.md` — DONE (24 components)
- [x] Step 10b: Generate `aidlc-docs/inception/application-design/component-methods.md` — DONE
- [x] Step 10c: Generate `aidlc-docs/inception/application-design/services.md` — DONE (5 services)
- [x] Step 10d: Generate `aidlc-docs/inception/application-design/component-dependency.md` — DONE
- [x] Step 10e: Generate `aidlc-docs/inception/application-design/application-design.md` — DONE
- [x] Step 11: Log approval prompt in audit.md — DONE
- [ ] Step 12: Present completion message — IN PROGRESS
- [ ] Step 13: Wait for explicit approval
- [ ] Step 15: Mark Application Design complete in aidlc-state.md
