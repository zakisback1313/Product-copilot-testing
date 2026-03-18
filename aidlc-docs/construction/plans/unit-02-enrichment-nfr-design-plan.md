# NFR Design Plan — UNIT-02: Enrichment Pipeline

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: LLM Retry Wrapper Placement

## Question 1
The LLM retry logic (tenacity, 2 retries, exponential backoff) needs to wrap LLM API calls. Where should the retry decorator live?

A) **Inside `LLMService.complete()` and `LLMService.get_embedding()`** — retry is built into the shared LLM service itself; all callers (classifier, product mapper, etc.) get retry automatically without knowing about it
B) **Inside each enrichment component** — each component (`SignalClassifier`, `ProductMapper`, etc.) wraps its own LLM call with retry; `LLMService` is a thin wrapper with no retry logic
C) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 2: DB Session Management Per Signal

## Question 2
Each enrichment step writes to its own table immediately after completing (BR-ENC-007). How should the SQLAlchemy session be managed across the 5 steps for a single signal?

A) **One session per signal** — a single session is opened at the start of `_enrich_single_signal()`, passed to all 5 steps, and closed at the end (after writing `EnrichmentStatus` and updating `RawSignal.is_enriched`)
B) **One session per step write** — each step opens and closes its own session independently; no shared session state across steps; `EnrichmentStatus` and `is_enriched` update each get their own session too
C) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 3: Enrichment Component Instantiation

## Question 3
`EnrichmentService` uses 5 enrichment components: `SignalClassifier`, `ProductMapper`, `ThemeClusterer`, `PersonaExtractor`, `SentimentAnalyzer`. When should these be instantiated?

A) **Once at `EnrichmentService.__init__()` startup** — components are created once and reused for every signal; prompts and configuration are loaded at init time (consistent with TSD-ENC-01 prompt caching)
B) **Per enrichment run** — components are instantiated fresh at the start of each `enrich_signals()` call; allows config to be refreshed between runs without restarting the container
C) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## NFR Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze UNIT-02 NFR requirements artifacts
- [x] Step 2: Create NFR Design plan (this document)
- [x] Step 3: Generate context-appropriate questions (3 questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-02-enrichment/nfr-design/nfr-design-patterns.md`
- [x] Step 6b: Generate `aidlc-docs/construction/unit-02-enrichment/nfr-design/logical-components.md`
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval — APPROVED (2026-03-18)
- [x] Step 9: Mark NFR Design UNIT-02 complete in aidlc-state.md
