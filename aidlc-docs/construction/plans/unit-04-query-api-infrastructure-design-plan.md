# Infrastructure Design Plan — UNIT-04: Query API + LLM Integration

**Unit**: UNIT-04 Query API + LLM Integration
**Stage**: CONSTRUCTION — Infrastructure Design
**Generated**: 2026-03-18

---

## Execution Checklist

### Planning
- [x] Step 1: Analyze functional + NFR design artifacts
- [x] Step 2: Create infrastructure design plan (this document)
- [x] Step 3: Generate context-appropriate questions
- [x] Step 4: Store plan
- [x] Step 5: Collect and analyze answers — DONE (Q1=B, no ambiguities)
- [x] Step 6: Resolve ambiguities — DONE (none)

### Generation (after answers)
- [x] Step 7: Generate `infrastructure-design.md` — DONE
- [x] Step 8: Generate `deployment-architecture.md` — DONE
- [x] Step 9: Update `shared-infrastructure.md` — DONE (removed knowledge container, removed query_sessions table)
- [x] Step 10: Update aidlc-state.md — DONE
- [x] Step 11: Present completion message — DONE
- [ ] Step 12: Wait for explicit approval

---

## Context

NFR decision Q15=B combined the API (UNIT-04) and knowledge service (UNIT-03) into one container (`product-copilot-api`, port 8000). This means:

- `product-copilot-knowledge` container (port 8001) from UNIT-03 is **removed**
- Knowledge layer components are **direct Python imports** in the API container
- The EnrichmentService (UNIT-02, runs in `product-copilot-ingestion`) currently calls `POST http://knowledge:8001/index/{source_name}` to trigger indexing — this URL is now dead

One question needed: where does the indexing trigger endpoint live in the combined API app?

---

## Questions

**Question 1**
The `EnrichmentService` (UNIT-02) calls `POST http://knowledge:8001/index/{source_name}` to trigger knowledge indexing after enrichment. With the combined container, this endpoint must move to the API app (port 8000). Where should it live?

A) **`/knowledge/index/{source_name}`** — new `/knowledge` router in the API app. `KNOWLEDGE_SERVICE_URL` changes from `http://knowledge:8001` to `http://api:8000`. Clean separation of concern in routes.
B) **`/ingestion/index/{source_name}`** — added to the existing `/ingestion` router in the API app (already has `/ingestion/trigger/{source_name}`). No new router needed; groups all ingestion-triggered operations together.
C) **Remove the HTTP trigger entirely** — `EnrichmentService` calls the knowledge indexing functions directly via Python import (combine enrichment + knowledge into the same container as well). This would merge UNIT-02 logic into the API container.

[Answer]:B

---
