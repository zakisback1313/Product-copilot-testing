# Functional Design Plan — UNIT-04: Query API + LLM Integration

**Phase**: CONSTRUCTION — Functional Design
**Unit**: UNIT-04 Query API + LLM Integration
**Directory**: `api/`
**Stories**: STR-014, STR-016, STR-017, STR-018, STR-019, STR-020, STR-021 (7 stories)

---

## Unit Context

UNIT-04 is the public-facing FastAPI application that:
1. Accepts natural-language queries from the frontend
2. Routes queries to one of 4 use-case handlers
3. Retrieves relevant context via the Knowledge Layer (HTTP calls to `product-copilot-knowledge:8001`)
4. Synthesizes LLM responses using retrieved context + prompt templates
5. Builds validated citations and attaches freshness labels
6. Exposes admin operations: source status, manual refresh, pipeline metrics, override queue

---

## Functional Design Steps

- [x] Step 1: Analyze unit context and stories — DONE
- [x] Step 2: Collect answers to clarifying questions — DONE (11 answers, no ambiguities)
- [x] Step 3: Generate domain entities document — DONE
- [x] Step 4: Generate business logic model document — DONE
- [x] Step 5: Generate business rules document — DONE

---

## Clarifying Questions

Please fill in the `[Answer]:` field for each question.

---

### Q1 — Query Routing Strategy

How should the system determine which use case (UC-01 Roadmap Synthesis, UC-02 Gap Detection, UC-03 Lost Deal Analysis, UC-04 Executive Insights) a user query belongs to?

**A)** LLM-based intent classification — send the query to the LLM to classify intent, then route. Most flexible but adds latency.
**B)** Keyword/pattern matching — a rule-based router checks for keywords ("gap", "lost deal", "executive brief", etc.) and routes deterministically. Zero latency.
**C)** Explicit `use_case` parameter — the client must pass a `use_case` field in the request body. No ambiguity.
**D)** Hybrid — keyword/pattern routing first; fall back to LLM classification only when no pattern matches.

[Answer]: a

---

### Q2 — LLM Synthesis: Context Window Construction

When building the LLM prompt for synthesis, how should retrieved search results be formatted as context?

**A)** All context chunks concatenated into a single system message with numbered `[1]`, `[2]` prefixes. Simple, fits most use cases.
**B)** Each context chunk as a separate user turn in the conversation (chat format). More structured but produces larger prompts.
**C)** First summarize chunks per theme, then pass summaries to synthesis LLM (chained calls). Best quality but slowest.

[Answer]: B

---

### Q3 — Citation Marker Weaving

How should `[1]`, `[2]`, `[3]` citation markers appear in the LLM synthesis output?

**A)** Instruct the LLM to include citation markers inline in its response text (e.g., "There were 42 complaints about login [1]."). The LLM decides placement.
**B)** LLM generates synthesis text without markers; post-processing appends a Sources section only (no inline markers in the body). Simpler but less useful.
**C)** LLM generates response with placeholder IDs; post-processing replaces them with formatted `[n]` markers.

[Answer]: A

---

### Q4 — QueryOrchestrationService vs Handler Responsibilities

How should work be split between the shared `QueryOrchestrationService` (SVC-04) and individual use-case handlers?

**A)** SVC-04 owns the full pipeline for all use cases: search → LLM synthesis → citations → freshness. Handlers are thin routing shims with use-case-specific filters and prompts only.
**B)** SVC-04 owns only shared infrastructure (knowledge service client, LLM client). Each handler implements its own search → synthesis → citations pipeline independently.
**C)** SVC-04 owns search + citations + freshness. Each handler owns only LLM synthesis with its own prompt template and response formatting.

[Answer]:A

---

### Q5 — Knowledge Service Integration Pattern

UNIT-03 knowledge service is a separate container at `http://knowledge:8001`. How should UNIT-04 call it?

**A)** HTTP client (`httpx` or `requests`) — each query call makes HTTP calls to `/search`, `/citations`, `/freshness`. Clean separation.
**B)** Direct Python import — import and instantiate `HybridSearchEngine`, `CitationEngine`, `FreshnessTracker` directly. Simpler but couples containers.

Note: The architecture decision in UNIT-03 established a standalone container with HTTP API. Option A is the canonical choice unless you want to override.

[Answer]: A

---

### Q6 — Admin Manual Refresh Rate Limiting

Where should the 10-minute rate limit for manual refresh be stored? (Per STR-026: max 1 refresh per source per 10 minutes)

**A)** In-memory dict in `AdminService` — simple, resets on restart. Acceptable for PoC.
**B)** PostgreSQL table — persists across restarts, consistent across containers. Slightly more complex.

[Answer]: A

---

### Q7 — LLM Prompt Template Storage

Where should synthesis prompt templates be stored? (one template per use case: UC-01 through UC-04)

**A)** Plain `.txt` files in `llm/prompts/` directory — easily editable without code changes. Read at startup.
**B)** Hardcoded Python f-strings in each handler — simplest, no file I/O. Harder to edit.
**C)** Jinja2 template files in `llm/prompts/` — supports variable substitution natively.

[Answer]: C

---

### Q8 — Query Response Schema

What should the `POST /query` endpoint return?

**A)** `{ "response": str, "citations": [...], "sources_section": str, "freshness_label": str, "use_case": str }` — fully structured, frontend renders each part.
**B)** `{ "response_with_citations": str, "sources_section": str, "freshness_label": str }` — response text already contains inline `[1]` markers, frontend just renders the text + sources section.
**C)** `{ "response": str, "metadata": { ... } }` — flat response with all metadata in a dict.

[Answer]: A

---

### Q9 — No-Results Handling

What should the API return when the Knowledge Service returns 0 results (HTTP 404 from `/search`)?

**A)** HTTP 200 with a structured "no data" response: `{ "response": "No relevant data found for your query.", "citations": [] }`. Frontend always gets 200.
**B)** HTTP 404 from the API itself — client must handle this explicitly.
**C)** HTTP 200 with a natural-language fallback message synthesized by the LLM from the query alone (no context). Risk: hallucination.

[Answer]: A

---

### Q10 — Admin Endpoints Scope

Which admin endpoints should UNIT-04 expose? (Select all that apply, or confirm the full list below)

**Full list**:
- `GET /admin/sources` — all sources with freshness + latest run status
- `POST /admin/sources/{source_name}/refresh` — trigger manual refresh (rate-limited)
- `GET /admin/metrics` — pipeline metrics (enrichment success rate, Milvus counts, avg run duration)
- `GET /admin/review-queue` — signals flagged for classification override
- `POST /admin/signals/{signal_id}/override` — submit classification override

**A)** All 5 above — implement full admin scope for UNIT-04.
**B)** Core 3 only (sources, refresh, metrics) — skip review queue and override for now (defer to post-PoC).
**C)** Different scope — specify in your answer.

[Answer]: A

---

### Q11 — ingestion Trigger Endpoint

UNIT-04 has an `/ingestion` router. What should it expose?

**A)** `POST /ingestion/trigger/{source_name}` — proxy to AdminService.trigger_refresh(). Separate from admin router for clarity.
**B)** Merge ingestion trigger into admin router as `POST /admin/sources/{source_name}/refresh` only. No separate `/ingestion` prefix.

[Answer]: A

---

## After Completing This Plan

Once all answers are filled in, the following functional design artifacts will be generated:
- `aidlc-docs/construction/unit-04-query-api/functional-design/domain-entities.md`
- `aidlc-docs/construction/unit-04-query-api/functional-design/business-logic-model.md`
- `aidlc-docs/construction/unit-04-query-api/functional-design/business-rules.md`
