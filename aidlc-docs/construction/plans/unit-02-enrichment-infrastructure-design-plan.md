# Infrastructure Design Plan — UNIT-02: Enrichment Pipeline

Please answer the question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Enrichment Service Container Placement

## Question 1
`EnrichmentService` is called directly by `IngestionOrchestrationService` as a Python method call (push trigger, Q1=A from functional design). Both services must run in the same Python process for this to work. How should UNIT-02 be deployed?

A) **Bundle into existing ingestion container** — `EnrichmentService` runs in the same `product-copilot-ingestion` container as ingestion. The ingestion Dockerfile is extended to also copy `enrichment/` and `llm/` modules. No new container.
B) **Separate `product-copilot-enrichment` container** — enrichment runs as its own container; the push trigger model (direct call) is replaced by an HTTP call or shared DB queue between containers. Adds complexity but better isolation.
C) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Infrastructure Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze UNIT-02 functional design, NFR design, and UNIT-01 infrastructure artifacts
- [x] Step 2: Create infrastructure design plan (this document)
- [x] Step 3: Generate context-appropriate questions (1 question)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-02-enrichment/infrastructure-design/infrastructure-design.md`
- [x] Step 6b: Generate `aidlc-docs/construction/unit-02-enrichment/infrastructure-design/deployment-architecture.md`
- [x] Step 6c: Update `aidlc-docs/construction/shared-infrastructure.md` (add enrichment DB tables)
- [x] Step 6d: Update `.env.example` (add UNIT-02 env vars)
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval — APPROVED (2026-03-18)
- [x] Step 9: Mark Infrastructure Design UNIT-02 complete in aidlc-state.md
