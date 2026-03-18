# Infrastructure Design Plan — UNIT-01: Data Ingestion Service

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Container Strategy

## Question 1
Should the ingestion service (APScheduler + connectors) run in its own dedicated Docker container, or share a container with the FastAPI API service?

A) **Dedicated container** — `ingestion/` runs as its own Docker image (`product-copilot-ingestion`). Separate process, separate restart policy, separate resource limits.
B) **Co-located with API** — ingestion service starts as a background thread inside the FastAPI container. One container handles both API serving and scheduled ingestion.
C) **Dedicated container for scheduler; connectors as one-off run commands** — APScheduler container runs the schedule; each connector can also be triggered manually via `docker compose run ingestion python -m ingestion.connectors.jira`
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 2: Local Development Orchestration

## Question 2
For PoC local development, what Docker orchestration approach should be used to run all services together?

A) **docker-compose only** — generate a `docker-compose.yml` at the repo root. Services: ingestion, api, postgres, milvus, frontend. Developers run `docker compose up`.
B) **docker-compose + individual Dockerfiles** — same as A, but also generate individual `Dockerfile` per service for future K8s image builds.
C) **docker-compose for PoC; K8s manifests deferred** — generate `docker-compose.yml` now; K8s deployment manifests are out of scope for PoC.
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 3: Secret / Credential Delivery

## Question 3
For PoC local development, how should connector credentials (JIRA_API_TOKEN, SF_CLIENT_SECRET, KLAS_PASSWORD, etc.) be supplied to containers at runtime?

A) **`.env` file at repo root** — developers copy `.env.example` to `.env`, fill in credentials. `docker-compose.yml` uses `env_file: .env`. `.env` is gitignored.
B) **Per-service `.env` files** — `ingestion/.env`, `api/.env`, etc. Keeps credential scope tighter per service.
C) **Environment variables only** — no `.env` file; developers set env vars in their shell or IDE. `docker-compose.yml` reads from host environment.
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## NFR Infrastructure Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze functional, NFR requirements, and NFR design artifacts
- [x] Step 2: Create infrastructure design plan (this document)
- [x] Step 3: Generate context-appropriate questions (3 targeted questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-01-ingestion/infrastructure-design/infrastructure-design.md` — DONE
- [x] Step 6b: Generate `aidlc-docs/construction/unit-01-ingestion/infrastructure-design/deployment-architecture.md` — DONE
- [x] Step 6c: Generate `aidlc-docs/construction/shared-infrastructure.md` — DONE
- [ ] Step 7: Present completion message — IN PROGRESS
- [ ] Step 8: Wait for explicit approval
- [ ] Step 9: Mark Infrastructure Design UNIT-01 complete in aidlc-state.md
