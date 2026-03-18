# Functional Design Plan — UNIT-01: Data Ingestion Service

Please answer each question below by filling in the letter choice after the `[Answer]:` tag.
Let me know when you're done.

---

## Section 1: Data Schema

## Question 1
What fields should the standard `RawSignal` schema include for signals (JSD tickets, KLAS verbatims, Salesforce deals)?

A) Minimal — source_id, source_type, raw_text, created_at, updated_at
B) Standard — source_id, source_type, raw_text, title, source_url, author, created_at, updated_at, metadata (dict)
C) Extended — source_id, source_type, raw_text, title, source_url, author, priority, status, tags, product_area_hint, created_at, updated_at, metadata (dict)
D) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Question 2
What fields should the standard `RawDocument` schema include for documents (Confluence pages, Google Drive files, JIRA IPD ideas)?

A) Minimal — doc_id, source_type, title, content_text, source_url, last_modified
B) Standard — doc_id, source_type, title, content_text, source_url, author, last_modified, version, metadata (dict)
C) Other (please describe after [Answer]: tag below)

[Answer]: B

---

## Section 2: Incremental Fetch Strategy

## Question 3
How should connectors determine which records to fetch on each run (incremental ingestion)?

A) Timestamp-based — store `last_run_at` per source; fetch all records updated since that timestamp
B) Full refresh — fetch all records every run and upsert by source_id (simpler, higher API load)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section 3: KLAS Connectivity

## Question 4
For design purposes, which KLAS ingestion approach should be implemented first?

A) Export file — KLAS exports data as CSV/JSON; connector reads from a configured file path or S3 location
B) Web scraping — connector scrapes KLAS web interface using a configured URL and credentials
C) Design both with a toggle (config flag to switch between export and scrape mode)
D) Other (please describe after [Answer]: tag below)

[Answer]: B

---

## Section 4: Customer Identity Mapping

## Question 5
How should the Salesforce ↔ JSD customer identity crosswalk be maintained?

A) Static file — a manually maintained CSV/JSON file checked into the repo (simple for PoC)
B) Database table — `customer_identity_map` table, updatable via admin UI
C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Functional Design Plan — Execution Checklist

### Planning
- [x] Step 1: Analyze unit context (unit-of-work.md + story map)
- [x] Step 2: Create functional design plan (this document)
- [x] Step 3: Generate context-appropriate questions (5 questions)
- [x] Step 4: Store plan (this file)
- [x] Step 5: Request user input
- [x] Step 5 (collect): Collect answers — DONE (2026-03-18)
- [x] Step 5 (analyze): Analyze for ambiguities — DONE (no ambiguities)

### Generation (after answers)
- [x] Step 6a: Generate `aidlc-docs/construction/unit-01-ingestion/functional-design/domain-entities.md` — DONE
- [x] Step 6b: Generate `aidlc-docs/construction/unit-01-ingestion/functional-design/business-logic-model.md` — DONE
- [x] Step 6c: Generate `aidlc-docs/construction/unit-01-ingestion/functional-design/business-rules.md` — DONE
- [ ] Step 7: Present completion message — IN PROGRESS
- [ ] Step 8: Wait for explicit approval
- [ ] Step 9: Mark Functional Design UNIT-01 complete in aidlc-state.md
