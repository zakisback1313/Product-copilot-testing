# Functional Design Plan — UNIT-02: Enrichment Pipeline

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Enrichment Trigger Mechanism

## Question 1
How should the EnrichmentService be triggered to process newly ingested signals and documents?

A) **Push from Ingestion** — `IngestionOrchestrationService` calls `EnrichmentService.enrich_new_records(new_record_ids)` directly after each successful connector run. Enrichment starts immediately after ingestion completes.
B) **Scheduled poll** — EnrichmentService runs on its own APScheduler schedule, querying for all `RawSignal` records where `is_enriched=False` and processing them in batches.
C) **Both** — Push trigger from Ingestion for real-time processing + a daily catch-up scheduled poll to handle any records missed (e.g., after enrichment failures).
D) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 2: Processing Batch Size

## Question 2
How many records should the EnrichmentService process per batch (per LLM call or per DB transaction)?

A) **1 record at a time** — one LLM call per signal; simple, easy to debug, slower for large backlogs
B) **Batch of 10** — send up to 10 signal texts in one LLM prompt; reduces LLM API calls
C) **Batch of 25** — larger batch; more efficient for backlog processing but larger prompt size
D) **Configurable via env var** — `ENRICHMENT_BATCH_SIZE`, default 10
E) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 3: Enrichment Metadata Schema

## Question 3
How should enrichment output be stored in the database?

A) **Single flat table** — one `enrichment_metadata` table with all enrichment fields per signal (classification, product_area, theme_label, personas_json, sentiment_score, sentiment_label). One row per signal.
B) **Separate tables per enrichment type** — `signal_classifications`, `signal_product_mappings`, `signal_themes`, etc. More normalized but more joins.
C) **Add enrichment columns directly to `ingested_signals`** — no separate table; enrichment fields are columns on RawSignal.
D) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 4: Theme Clustering Approach

## Question 4
Theme clustering (STR-008) groups semantically similar signals. Since clustering requires multiple signals to form meaningful themes, how should it work in the context of incremental enrichment?

A) **Assign to nearest existing cluster** — maintain a set of cluster centroids; assign each new signal to the nearest centroid. If distance > threshold, create a new cluster. Re-compute centroids periodically (e.g., daily).
B) **Full re-cluster on each enrichment run** — cluster ALL enriched signals from scratch on every run using K-means or DBSCAN. Simpler but slower at scale.
C) **LLM-based thematic grouping** — prompt the LLM with a batch of signals and ask it to assign a theme label from a predefined or emergent taxonomy (no vector clustering). Each signal gets a theme label.
D) **Deferred** — theme clustering is implemented as a separate periodic job that runs independently of per-signal enrichment. Per-signal enrichment only handles steps 1, 2, 4, 5 (classification, mapping, persona, sentiment); clustering is batch-only.
E) Other (please describe after [Answer]: tag below)

[Answer]:A

---

## Section 5: Partial Enrichment Error Handling

## Question 5
If one enrichment step fails for a signal (e.g., LLM timeout during classification), how should the system handle it?

A) **Skip the signal entirely** — mark `is_enriched=False`, log WARNING, retry on next enrichment run. The signal stays in the queue.
B) **Partial enrichment allowed** — store whichever steps succeeded; mark `is_enriched=True` with a `enrichment_status='PARTIAL'` flag. Downstream can use partial results.
C) **Fail fast** — if any enrichment step fails, the entire enrichment run is aborted (not just the signal). Suitable for strict consistency requirements.
D) **Per-step retry then skip** — retry each failed step up to 2 times; if still failing, mark that step as `FAILED` in metadata and continue to the next step. Signal is marked `is_enriched=True` with partial data.
E) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Section 6: Product Area Taxonomy

## Question 6
The Product Mapper (COMP-08) classifies signals to a product area. How should the product area taxonomy be defined?

A) **Hardcoded list in config** — a fixed list of product areas defined in `enrichment/config.py` (e.g., `["Analytics", "Interoperability", "Care Management", "Population Health", "Platform"]`). Updated by editing the config file.
B) **Environment variable list** — `PRODUCT_AREAS` env var with comma-separated values. Allows runtime changes without code deployment.
C) **Loaded from a JSON/YAML config file** — `enrichment/data/product_areas.json`; developer-maintained; reloaded on service restart.
D) **Derived from roadmap documents** — LLM extracts product areas dynamically from ingested Google Drive/Confluence documents. No predefined list.
E) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Functional Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze unit context (unit-of-work.md, story map, application design)
- [x] Step 2: Create functional design plan (this document)
- [x] Step 3: Generate context-appropriate questions (6 questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input — DONE
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-02-enrichment/functional-design/domain-entities.md`
- [x] Step 6b: Generate `aidlc-docs/construction/unit-02-enrichment/functional-design/business-logic-model.md`
- [x] Step 6c: Generate `aidlc-docs/construction/unit-02-enrichment/functional-design/business-rules.md`
- [x] Step 7: Present completion message
- [x] Step 8: Wait for explicit approval — APPROVED (2026-03-18)
- [x] Step 9: Mark Functional Design UNIT-02 complete in aidlc-state.md
