# User Stories — Innovaccer Product Copilot

**Generated**: 2026-03-17
**Phase**: INCEPTION — User Stories
**Structure**: Flat stories, feature-based groupings
**Criteria**: INVEST — Independent, Negotiable, Valuable, Estimable, Small, Testable

---

## Story Format

Each story follows this format:

```
**[STR-XXX]** | Priority: [Must Have / Should Have / Could Have]
As a [persona], I want to [action] so that [value].

**Acceptance Criteria** (Given/When/Then):
- Given / When / Then scenarios
- Error states
- Empty result states
- Citation validation (where applicable)

**Technical Notes**: Dependencies and developer context.
```

---

## Feature Group 1: Data Ingestion

---

**[STR-001]** | Priority: Must Have
As a **Data Admin**, I want to configure a JIRA (IPD + JSD) data source connection so that the Copilot can pull Jira Ideas and Service Desk tickets on a daily schedule.

**Acceptance Criteria**:
- **Given** I am on the data source configuration screen, **When** I enter the JIRA base URL, API token, and project keys (IPD and JSD), **Then** the system validates the credentials and shows a "Connection Successful" confirmation.
- **Given** valid JIRA credentials are saved, **When** the daily ingestion runs, **Then** all open and recently updated Jira Ideas and JSD tickets are pulled and stored.
- **Given** I enter invalid JIRA credentials, **When** I submit the form, **Then** the system returns a clear error message identifying the failed validation (e.g., "Invalid API token") without exposing internal stack traces.
- **Given** a JIRA API rate limit is hit during ingestion, **When** the agent encounters HTTP 429, **Then** it applies exponential backoff and retries, logging the delay without failing the entire run.
- **Given** no JIRA connection is configured, **When** a user queries topics dependent on JIRA data, **Then** the Copilot response indicates "JIRA data is not yet available — contact your Data Admin."

**Technical Notes**: Depends on JIRA API credentials provisioned by IT (owner: Pankaj Ranjan). Uses JIRA REST API v3. Credentials stored in secrets manager (not in code or env files directly). Required before STR-014 through STR-017.

---

**[STR-002]** | Priority: Must Have
As a **Data Admin**, I want to configure a Salesforce data source connection so that CRM signals and brand-to-solution mapping data are available for lost deal analysis.

**Acceptance Criteria**:
- **Given** I enter a Salesforce instance URL, OAuth client ID, client secret, and read-only access scope, **When** I test the connection, **Then** the system confirms successful authentication and displays the accessible objects (Opportunity, Account).
- **Given** valid Salesforce credentials, **When** the daily ingestion runs, **Then** closed-lost opportunities with their reasons, products, and associated account data are pulled.
- **Given** Salesforce OAuth token expires mid-ingestion, **When** the agent detects a 401 response, **Then** it automatically refreshes the token and resumes without data loss.
- **Given** a Salesforce API call returns an empty result set, **When** ingestion completes, **Then** the system logs "0 records updated" with a timestamp and does not treat this as an error.
- **Given** Salesforce credentials are invalid, **When** a lost deal analysis query is run, **Then** the Copilot response includes a note: "Salesforce data unavailable — contact your Data Admin."

**Technical Notes**: Requires Salesforce read-only OAuth2 connected app (owner: Rishabh Garg). Required before STR-018 and STR-019.

---

**[STR-003]** | Priority: Must Have
As a **Data Admin**, I want to configure a KLAS data source connection so that customer feedback verbatims are available for roadmap signal analysis.

**Acceptance Criteria**:
- **Given** I provide KLAS web scrapping or export configuration, **When** I test the connection, **Then** the system confirms successful access to KLAS feedback records.
- **Given** valid KLAS configuration, **When** the daily ingestion runs, **Then** all available customer feedback verbatims are pulled and stored with source attribution (KLAS).
- **Given** the KLAS API is unreachable (network timeout), **When** ingestion is attempted, **Then** the system logs the failure, marks KLAS freshness as "stale," and retries on next scheduled run.
- **Given** KLAS data is stale (last refresh > 24 hours), **When** a user views a Copilot response containing KLAS signals, **Then** the response includes a freshness warning: "KLAS data last updated [date]."

**Technical Notes**: Connectivity TBD — pending IT coordination (owner: Aniket Shukla). Required before STR-014 through STR-016.

---

**[STR-004]** | Priority: Must Have
As a **Data Admin**, I want to configure Confluence data source connections for Release Notes and PRDs so that product documentation is available as context in Copilot responses.

**Acceptance Criteria**:
- **Given** I provide a Confluence base URL, API token, and target space/page IDs (GA Release Notes page, PRDs space), **When** I test the connection, **Then** the system confirms access to both page targets.
- **Given** valid Confluence configuration, **When** daily ingestion runs, **Then** content from the GA Release Notes page and all PRD pages in scope is pulled, parsed to plain text, and indexed.
- **Given** a Confluence page is updated between ingestion runs, **When** the next daily ingestion completes, **Then** the updated content replaces the previous version in the knowledge store with a new freshness timestamp.
- **Given** a Confluence page is deleted or access is revoked, **When** ingestion runs, **Then** the system logs a warning and retains the last known version rather than deleting it, pending admin review.

**Technical Notes**: Confluence API access required for Release Notes (page: GA Release Notes) and PRDs space. Required before STR-014 and STR-016.

---

**[STR-005]** | Priority: Must Have
As a **Data Admin**, I want to configure Google Drive data source connections for Long Term Roadmap, User Guides, and PRSM documents so that strategic planning documents are available to the Copilot.

**Acceptance Criteria**:
- **Given** I provide a Google service account key and the target Google Drive folder IDs (Roadmap, User Guides, PRSM), **When** I test the connection, **Then** the system lists accessible files in each folder.
- **Given** valid Google Drive configuration, **When** daily ingestion runs, **Then** all documents (Google Docs, Slides, PDFs) in the configured folders are pulled and indexed.
- **Given** a document in Google Drive is updated, **When** the next daily ingestion runs, **Then** the updated version is re-indexed and the freshness timestamp is updated.
- **Given** a Google Drive folder is empty, **When** ingestion runs, **Then** the system logs "0 documents found in [folder name]" without treating it as an error.
- **Given** the service account lacks access to a file, **When** ingestion encounters it, **Then** the file is skipped and logged as "access denied" without stopping the full run.

**Technical Notes**: Google Drive service account must be provisioned and shared on target folders. Required before STR-017 and STR-020.

---

## Feature Group 2: Enrichment Pipeline

---

**[STR-006]** | Priority: Must Have
As an **Ingestion Agent**, I want to automatically classify each JSD ticket as Bug, Enhancement, or Configuration/Support Query so that downstream signal synthesis is based on clean, structured data.

**Acceptance Criteria**:
- **Given** a new JSD ticket is ingested, **When** the enrichment pipeline runs, **Then** the ticket is assigned a classification label (Bug / Enhancement / Configuration/Support) with a confidence score (0–1).
- **Given** a ticket's confidence score is below 0.7, **When** classification is assigned, **Then** the ticket is flagged for human review and surfaced in the admin review queue.
- **Given** a Data Admin overrides a classification via the admin UI, **When** the override is saved, **Then** the ticket's label is updated immediately and the model's feedback loop records the correction.
- **Given** a batch of 1,000 JSD tickets is processed, **When** enrichment completes, **Then** classification results are written to the database within the ingestion run window.
- **Given** the LLM service (Truefoundary API) is unavailable during enrichment, **When** a classification call fails, **Then** the ticket is marked "unclassified" and queued for retry on the next run; the run does not fail entirely.

**Technical Notes**: Uses Truefoundary API (Claude LLM) for classification inference. Requires STR-001 (JIRA ingestion). Base URL and API key must be provided via environment variables (`TRUEFOUNDRY_BASE_URL`, `TRUEFOUNDRY_API_KEY`).

---

**[STR-007]** | Priority: Must Have
As an **Ingestion Agent**, I want to map each ingested signal (JSD ticket, KLAS feedback) to a product area or solution so that queries can be filtered and synthesized by product domain.

**Acceptance Criteria**:
- **Given** a classified JSD ticket is processed, **When** product mapping runs, **Then** the ticket is assigned to one or more product areas (e.g., "RCM", "Care Management") with a confidence score.
- **Given** a ticket cannot be confidently mapped to a product area (confidence < 0.6), **When** mapping completes, **Then** it is tagged as "Unassigned" and flagged for human review.
- **Given** product taxonomy is updated (new product areas added), **When** the next ingestion run occurs, **Then** new taxonomy labels are applied to incoming signals without requiring a pipeline restart.
- **Given** a signal is mapped to a product area, **When** a user queries that product area, **Then** only signals mapped to that area are returned (no cross-contamination from other areas).

**Technical Notes**: Product taxonomy maintained as a configuration file. Depends on STR-006 (classification). Uses Truefoundary API for inference.

---

**[STR-008]** | Priority: Must Have
As an **Ingestion Agent**, I want to cluster semantically similar signals into themes so that Copilot responses surface actionable patterns rather than raw individual tickets.

**Acceptance Criteria**:
- **Given** a set of JSD tickets and KLAS verbatims are ingested and classified, **When** theme clustering runs, **Then** signals are grouped into named clusters (e.g., "Slow report generation", "Missing bulk export feature").
- **Given** a new signal is ingested between clustering runs, **When** the next clustering run completes, **Then** the signal is assigned to an existing cluster or triggers a new cluster if it is sufficiently different.
- **Given** a user queries "what are the top themes in JSD for RCM?", **When** the Copilot responds, **Then** the response presents clusters ranked by frequency with signal counts and representative examples.
- **Given** a cluster contains fewer than 3 signals, **When** displayed, **Then** it is labeled as a "Low-signal theme" and presented separately from high-confidence clusters.

**Technical Notes**: Vector-based clustering using pgvector / Milvus embeddings. Depends on STR-006 and STR-007. Cluster labels generated via Truefoundary API.

---

**[STR-009]** | Priority: Should Have
As an **Ingestion Agent**, I want to extract personas and topics referenced in each signal so that Copilot responses can be filtered by customer role or product topic.

**Acceptance Criteria**:
- **Given** a JSD ticket or KLAS verbatim is processed, **When** persona/topic extraction runs, **Then** referenced personas (e.g., "nurse", "biller", "admin") and topics (e.g., "reporting", "scheduling", "billing") are tagged.
- **Given** no persona is clearly identifiable in a signal, **When** extraction runs, **Then** the signal is tagged "Unknown persona" and the topic tags are still populated where possible.
- **Given** a user queries "what are nurses complaining about in Care Management?", **When** the Copilot responds, **Then** only signals tagged with the "nurse" persona and "Care Management" product area are returned.

**Technical Notes**: Depends on STR-007. Uses Truefoundary API for extraction. Persona taxonomy defined in a configuration file.

---

**[STR-010]** | Priority: Should Have
As an **Ingestion Agent**, I want to run sentiment analysis on all ingested customer feedback signals so that Copilot responses can surface sentiment trends alongside signal counts.

**Acceptance Criteria**:
- **Given** a signal is ingested and enriched, **When** sentiment analysis runs, **Then** each signal is assigned a sentiment label (Positive / Neutral / Negative) with a score (0–1).
- **Given** a user asks "how has customer sentiment for RCM trended this quarter?", **When** the Copilot responds, **Then** the response includes a sentiment trend summary with the proportion of positive/negative signals over time, with source citations.
- **Given** a signal is too short or ambiguous to score, **When** analysis runs, **Then** it is labeled "Sentiment Undetermined" and excluded from trend calculations.

**Technical Notes**: Depends on STR-006. Uses Truefoundary API. Sentiment scores stored in the enrichment metadata table.

---

## Feature Group 3: Knowledge Layer

---

**[STR-011]** | Priority: Must Have
As an **Ingestion Agent**, I want to index all enriched signals and documents into a hybrid vector + keyword search store so that Copilot queries can retrieve the most relevant context efficiently.

**Acceptance Criteria**:
- **Given** an enriched signal or document is ready after the pipeline, **When** indexing runs, **Then** it is stored with both a vector embedding and keyword-searchable metadata in the vector store (pgvector or Milvus).
- **Given** a user query is submitted, **When** retrieval runs, **Then** the system uses hybrid search (semantic + BM25/keyword) to return the top-K most relevant chunks within the configured latency budget.
- **Given** the vector store is unavailable, **When** a query is submitted, **Then** the system returns a graceful error: "Knowledge base temporarily unavailable. Please try again shortly." and logs the failure.
- **Given** a document is re-indexed due to an update, **When** the new version is stored, **Then** the old version is replaced and the freshness timestamp is updated.

**Technical Notes**: Vector store is pgvector (PostgreSQL) or Milvus — configurable via environment variable. Embedding model configured as part of the pipeline. Depends on STR-006 through STR-010.

---

**[STR-012]** | Priority: Must Have
As a **Product Manager**, I want to see data freshness indicators on Copilot responses so that I know how current the underlying data is before using it for decisions.

**Acceptance Criteria**:
- **Given** a Copilot response is generated, **When** the response is displayed, **Then** each cited source includes its last-updated timestamp (e.g., "JIRA JSD — last refreshed 2 hours ago").
- **Given** a data source has not been refreshed in more than 24 hours, **When** the response is displayed, **Then** a warning banner is shown: "Some data sources may be stale. Last refresh: [timestamp]."
- **Given** all data sources are current (refreshed within 24 hours), **When** a response is displayed, **Then** freshness is shown as "Up to date" without warnings.

**Technical Notes**: Freshness metadata written by the Ingestion Agent after each successful run (STR-001 through STR-005).

---

**[STR-013]** | Priority: Must Have
As a **Product Manager**, I want every Copilot response to include source citations so that I can verify claims and trace insights back to original data.

**Acceptance Criteria**:
- **Given** a Copilot query is submitted and results are found, **When** the response is generated, **Then** every factual claim includes an inline citation referencing the source (e.g., "[JSD-4821]", "[KLAS: Acme Health 2025-Q3]", "[Confluence: GA Release Notes v4.2]").
- **Given** a Copilot query returns results, **When** the response is displayed, **Then** a "Sources" section at the bottom lists all cited references with source type, identifier, and date.
- **Given** a query returns no relevant results, **When** the response is generated, **Then** the Copilot states "No relevant data found for this query" and does NOT fabricate citations.
- **Given** a source document was deleted after indexing, **When** its citation is referenced in a response, **Then** the citation is marked "[Source no longer available]" and the response is still surfaced.

**Technical Notes**: Citation generation is a mandatory output field of the LLM response schema. Citations must be validated against indexed source IDs before being included in the response. This story is a dependency for all query/response stories (STR-014 through STR-021).

---

## Feature Group 4: Query / Response — Roadmap Signal Synthesis (UC-01)

---

**[STR-014]** | Priority: Must Have
As a **Product Manager**, I want to query the Copilot for a synthesized view of JSD and KLAS signals for a specific product area so that I can understand what customers are asking for without manually reading hundreds of tickets.

**Acceptance Criteria**:
- **Given** I type "Synthesize customer signals for Care Management from the last quarter", **When** I submit the query, **Then** the Copilot returns a structured response: top themes by frequency, bug vs. enhancement breakdown, and a short narrative summary — all within 30 seconds.
- **Given** the query returns signal themes, **When** the response is displayed, **Then** each theme includes a signal count, representative examples (2–3 tickets), and source citations (JIRA JSD IDs or KLAS references). Response MUST include source citations.
- **Given** the query specifies a time range (e.g., "last quarter"), **When** results are retrieved, **Then** only signals ingested within that time window are included.
- **Given** no signals exist for the specified product area and time range, **When** the query runs, **Then** the Copilot responds: "No signals found for [product area] in [time range]. This may indicate a data ingestion gap — check with your Data Admin."
- **Given** the enrichment pipeline has flagged signals as "unclassified", **When** a synthesis query runs, **Then** unclassified signals are excluded from theme counts and a footnote is shown: "X signals excluded pending classification review."
- **Given** the LLM service is unavailable, **When** a synthesis query is submitted, **Then** the Copilot returns: "Unable to process your query at this time. Please try again later." and the error is logged.

**Technical Notes**: Depends on STR-006 (classification), STR-007 (product mapping), STR-008 (clustering), STR-011 (vector store), STR-013 (citations). Product area filter applied at retrieval layer.

---

**[STR-015]** | Priority: Should Have
As a **Product Manager**, I want to review and override the bug/enhancement classification of individual tickets so that I can correct misclassifications before using signal data for planning.

**Acceptance Criteria**:
- **Given** I view a Copilot synthesis response, **When** I click on a cited ticket, **Then** I can see its current classification and confidence score.
- **Given** I disagree with a ticket's classification, **When** I select the correct label and submit the override, **Then** the ticket is immediately reclassified and a confirmation is shown.
- **Given** an override is submitted, **When** the next enrichment run processes new data, **Then** the override is preserved and not overwritten by the model.
- **Given** a batch of tickets needs reclassification, **When** I select multiple tickets in the admin view, **Then** I can apply a bulk classification override.

**Technical Notes**: Override writes directly to the enrichment metadata table. Feedback loop integration (future) can use overrides as training signal.

---

## Feature Group 5: Query / Response — Roadmap Gap Detection (UC-02)

---

**[STR-016]** | Priority: Must Have
As a **Product Leader**, I want to ask the Copilot whether a specific customer demand is already planned on the roadmap so that I can quickly identify gaps and prioritization opportunities.

**Acceptance Criteria**:
- **Given** I query "Are customers asking for bulk export in RCM, and is it planned?", **When** the Copilot processes the query, **Then** it returns: demand signal count + source, current Jira Ideas status (planned / not planned / in progress), and a gap assessment (covered / partial gap / full gap).
- **Given** Jira Ideas (IPD) contains a matching item, **When** the gap is assessed, **Then** the response includes the Jira Idea ID, target quarter, and completion status as the authoritative roadmap reference. Response MUST include source citations.
- **Given** no Jira Idea covers the demand, **When** the gap is assessed, **Then** the response explicitly states: "No planned Jira Idea found covering this demand. This represents a roadmap gap."
- **Given** a PRD exists that addresses the demand but Jira Ideas does not confirm planning, **When** the gap is assessed, **Then** the Copilot notes the PRD reference but still flags the item as "unconfirmed in roadmap (no Jira Idea)" per the source-of-truth hierarchy.
- **Given** the query is ambiguous (e.g., "What gaps do we have?"), **When** the Copilot processes it, **Then** it asks a clarifying question: "Which product area would you like me to analyze for roadmap gaps?"
- **Given** no demand signals exist for a queried topic, **When** gap detection runs, **Then** the Copilot responds: "No customer demand signals found for this topic in the current data set."

**Technical Notes**: Source of truth for roadmap = Jira Ideas (IPD) (per requirements). PRDs from Confluence are supplementary context only. Depends on STR-001 (JIRA ingestion), STR-004 (Confluence), STR-011, STR-013.

---

**[STR-017]** | Priority: Must Have
As a **Product Manager**, I want to view a summary of all roadmap gaps for my product area so that I can proactively address unplanned customer demands during planning cycles.

**Acceptance Criteria**:
- **Given** I query "Show me all roadmap gaps for Care Management", **When** the Copilot responds, **Then** it returns a ranked list of unmet demands: demand signal count, example customer signals, and absence of a covering Jira Idea. Response MUST include source citations.
- **Given** the list contains more than 10 gaps, **When** displayed, **Then** the top 10 are shown by demand signal count and a "Show more" option is available.
- **Given** a gap I previously identified now has a new Jira Idea covering it, **When** I re-run the query, **Then** the item is no longer shown as a gap.
- **Given** no gaps exist for a product area, **When** the query runs, **Then** the Copilot responds: "All significant customer demands for [product area] appear to be covered on the roadmap."

**Technical Notes**: Depends on STR-016. Requires both JIRA (STR-001) and Google Drive roadmap documents (STR-005) to be ingested.

---

## Feature Group 6: Query / Response — Lost Deal Analysis (UC-03)

---

**[STR-018]** | Priority: Must Have
As a **Product Manager**, I want to ask the Copilot to analyze recent lost deals for a product area so that I can identify top product gaps and competitive patterns driving losses.

**Acceptance Criteria**:
- **Given** I query "Analyze recent lost deals for RCM and identify top drivers", **When** the Copilot responds, **Then** it returns: top loss reasons (ranked), recurring product gaps, competitive patterns, and persona-specific objections — all with source citations. Response MUST include source citations.
- **Given** Salesforce data contains loss reasons for the queried period, **When** the response is generated, **Then** each driver is linked to a Salesforce opportunity count and, where available, transcript/KLAS evidence.
- **Given** fewer than 3 lost deals exist for the queried product area in the time range, **When** the query runs, **Then** the Copilot returns available data with a disclaimer: "Limited deal data available ([N] deals). Findings may not be statistically significant."
- **Given** I specify a time range (e.g., "last 6 months"), **When** results are retrieved, **Then** only closed-lost opportunities within that range are included.
- **Given** Salesforce data is unavailable, **When** a lost deal analysis query is submitted, **Then** the Copilot responds: "Lost deal analysis requires Salesforce data, which is currently unavailable. Contact your Data Admin."
- **Given** the query mentions a competitor by name (e.g., "how often did we lose to Epic?"), **When** the Copilot responds, **Then** it surfaces any mention of that competitor in available loss reasons or KLAS data with appropriate caveats on data coverage.

**Technical Notes**: Depends on STR-002 (Salesforce ingestion), STR-011, STR-013. Competitive signal extraction is best-effort from available Salesforce and KLAS data; no competitive web crawl in Phase 1.

---

**[STR-019]** | Priority: Should Have
As a **Product Strategy/Ops Analyst**, I want to view lost deal trends over time so that I can identify whether product gaps driving losses are improving or worsening.

**Acceptance Criteria**:
- **Given** I query "Show me the trend of lost deal drivers for RCM over the past 4 quarters", **When** the Copilot responds, **Then** it returns a QoQ breakdown of top loss drivers with signal counts per quarter. Response MUST include source citations.
- **Given** there is insufficient data for one or more quarters, **When** the response is generated, **Then** the affected quarters are marked "Insufficient data ([N] deals)" and excluded from trend calculations.
- **Given** the trend shows a worsening pattern (driver increasing QoQ), **When** the response is displayed, **Then** the Copilot highlights this with a flag: "Increasing trend — this driver has grown [X]% over the past [N] quarters."

**Technical Notes**: Requires Salesforce historical data (STR-002). Trend calculation done at query time using indexed deal metadata.

---

## Feature Group 7: Query / Response — Executive Insight Generation (UC-04)

---

**[STR-020]** | Priority: Must Have
As an **Executive Leader**, I want to generate an on-demand executive insight brief covering top risks, competitive pressure, and investment signals so that I can make informed decisions quickly.

**Acceptance Criteria**:
- **Given** I query "Generate an executive insight brief for this quarter", **When** the Copilot responds, **Then** it returns a concise, structured brief covering: top 3 risk areas, key competitive pressures, and emerging investment signals — all within 30 seconds. Response MUST include source citations.
- **Given** the brief is generated, **When** it is displayed, **Then** each insight is supported by at least one cited data point (KLAS, JSD, Salesforce, or roadmap data).
- **Given** there is no relevant data for a requested insight category (e.g., no competitive signals available), **When** the response is generated, **Then** that section is explicitly marked "Insufficient data available for this insight."
- **Given** an executive queries the same brief topic two weeks in a row, **When** new data has been ingested since the last query, **Then** the response reflects the updated data rather than a cached version.
- **Given** the LLM generates an insight without supporting data, **When** the response is reviewed internally, **Then** the system does NOT include uncited claims — the LLM is constrained to only reference indexed, cited content.

**Technical Notes**: Depends on all ingestion stories (STR-001 through STR-005), STR-011, STR-013. LLM prompt must be constrained to indexed data only (no hallucination of external facts). Uses Truefoundary API.

---

**[STR-021]** | Priority: Must Have
As a **Product Strategy/Ops Analyst**, I want to query QoQ complaint theme trends and rising risk areas so that I can prepare executive briefings with trend-backed narratives.

**Acceptance Criteria**:
- **Given** I query "Compare top customer complaint themes this quarter vs. last quarter", **When** the Copilot responds, **Then** it returns a side-by-side QoQ comparison of top themes with signal counts and trend direction (rising/falling/stable). Response MUST include source citations.
- **Given** a theme is new this quarter (not present last quarter), **When** displayed, **Then** it is flagged as "New theme this quarter."
- **Given** a theme has grown by more than 25% QoQ, **When** displayed, **Then** it is flagged as "Rising risk" with the growth percentage.
- **Given** data for a prior quarter is incomplete (< 30 days of data), **When** the comparison is generated, **Then** the affected quarter is noted as "Partial data — trend may not be representative."

**Technical Notes**: Depends on STR-006 (classification), STR-008 (clustering), STR-011, STR-013. Quarter boundaries calculated from calendar year.

---

## Feature Group 8: Web UI

---

**[STR-022]** | Priority: Must Have
As a **Product Manager**, I want a web-based chat interface so that I can type natural-language queries and receive Copilot responses without needing a separate tool.

**Acceptance Criteria**:
- **Given** I open the Copilot web application, **When** the page loads, **Then** a chat input box and conversation thread are visible within 3 seconds.
- **Given** I type a query and press Enter (or click Submit), **When** the query is submitted, **Then** a loading indicator is shown immediately and the response appears within 30 seconds.
- **Given** the response is loading, **When** it takes longer than 5 seconds, **Then** a progress message is shown: "Synthesizing insights from your data sources…"
- **Given** the response generation fails, **When** an error occurs, **Then** the UI shows: "Something went wrong. Please try your query again." without exposing internal error details.
- **Given** I am on the Copilot web app, **When** I access it from the internal network, **Then** no login is required (no-auth PoC mode per requirements).

**Technical Notes**: React or similar frontend framework. API backend: FastAPI. No authentication layer for Phase 1 PoC. HTTP security headers must be configured per SECURITY-04.

---

**[STR-023]** | Priority: Must Have
As a **Product Leader**, I want Copilot responses to display citations in a readable format so that I can trust the insights and trace them back to source data.

**Acceptance Criteria**:
- **Given** the Copilot returns a response with citations, **When** it is displayed, **Then** inline citation markers (e.g., [1], [2]) are shown within the response text, and a "Sources" section at the bottom lists each reference.
- **Given** a citation references a JIRA ticket, **When** I click it, **Then** the ticket ID and summary are shown in a tooltip or side panel.
- **Given** a citation references a Confluence page, **When** I click it, **Then** the page title and a brief excerpt are shown.
- **Given** a response contains no citations (which should never occur for response stories), **When** it is rendered, **Then** the UI logs a warning and displays a banner: "This response has no citations. Please treat with caution."
- **Given** a data source freshness warning exists, **When** the response is displayed, **Then** the freshness warning appears above the Sources section.

**Technical Notes**: Citation rendering component is reused across all use case responses. Depends on STR-013 (citation generation).

---

**[STR-024]** | Priority: Should Have
As a **Product Manager**, I want to view and revisit my previous Copilot queries and responses within a session so that I can refer back to earlier insights without re-running the same query.

**Acceptance Criteria**:
- **Given** I have submitted multiple queries in a session, **When** I scroll up in the chat interface, **Then** all previous queries and responses in the current session are visible.
- **Given** I close and reopen the browser tab, **When** the app reloads, **Then** the previous session history is NOT persisted (session-scoped only for Phase 1).
- **Given** I want to reuse a previous query, **When** I click on it in the history, **Then** the query text is pre-filled in the input box for re-submission or editing.

**Technical Notes**: Session state is in-memory only for Phase 1. No persistent query history storage.

---

## Feature Group 9: Admin & Monitoring

---

**[STR-025]** | Priority: Must Have
As a **Data Admin**, I want to view the ingestion status and data freshness for each configured source so that I can quickly identify and resolve pipeline failures.

**Acceptance Criteria**:
- **Given** I navigate to the admin dashboard, **When** the page loads, **Then** I see a table of all configured data sources with: last run time, status (Success / Failed / Running), record count ingested, and freshness timestamp.
- **Given** an ingestion run has failed for a source, **When** I view the dashboard, **Then** the failed source is highlighted in red and a "View Error Log" link is available.
- **Given** I click "View Error Log", **When** the log is displayed, **Then** I see the error message, timestamp, and affected stage (connection / fetch / enrichment / indexing) — without internal stack traces in the UI.
- **Given** all sources are healthy, **When** I view the dashboard, **Then** a green "All systems healthy" status banner is shown.

**Technical Notes**: Admin dashboard is a separate route in the web app (`/admin`). Ingestion run metadata stored in a status table. No auth for Phase 1 PoC.

---

**[STR-026]** | Priority: Must Have
As a **Data Admin**, I want to manually trigger a data refresh for a specific source so that I can update data outside the daily schedule when needed.

**Acceptance Criteria**:
- **Given** I am on the admin dashboard, **When** I click "Refresh Now" for a data source, **Then** a new ingestion run starts immediately for that source and the status updates to "Running."
- **Given** a manual refresh is already running for a source, **When** I click "Refresh Now" again, **Then** the button is disabled and a message shows: "Refresh already in progress."
- **Given** a manual refresh completes successfully, **When** the run finishes, **Then** the dashboard updates the last run time and freshness timestamp for that source.
- **Given** a manual refresh fails, **When** it finishes, **Then** the error is shown in the dashboard status table and logged.

**Technical Notes**: Triggers the ingestion agent on-demand via an internal API endpoint. Rate-limit manual refreshes to prevent abuse (max 1 per source per 10 minutes).

---

**[STR-027]** | Priority: Must Have
As a **Data Admin**, I want the system to send alerts when an ingestion run fails so that I can respond to data pipeline issues before they impact Copilot users.

**Acceptance Criteria**:
- **Given** an ingestion run fails for any configured source, **When** the failure is detected, **Then** an alert is logged and an error notification is triggered (log-based alert for Phase 1 PoC; email/Slack in future phases).
- **Given** a source has not refreshed successfully in more than 36 hours, **When** the monitoring check runs, **Then** a "Stale data" alert is triggered for that source.
- **Given** the vector store indexing step fails, **When** the failure is detected, **Then** the alert specifies: "Indexing failure — new data may not be queryable. Check vector store connectivity."
- **Given** an alert is triggered, **When** it is logged, **Then** it includes: source name, failure stage, timestamp, and error message — without internal credentials or stack traces.

**Technical Notes**: Alert logging per SECURITY-14. Phase 1: log-based alerts with structured log entries. Phase 2: integrate with Slack/email notification. Log retention minimum 90 days.

---

**[STR-028]** | Priority: Should Have
As a **Data Admin**, I want to view pipeline health metrics (record counts, enrichment success rates, latency) so that I can detect degradation before it affects Copilot response quality.

**Acceptance Criteria**:
- **Given** I navigate to the monitoring view in the admin dashboard, **When** the page loads, **Then** I see: total records ingested per source (last 7 days), enrichment classification success rate (%), average ingestion run duration, and vector store document count.
- **Given** the enrichment success rate drops below 80%, **When** the metric is displayed, **Then** it is highlighted in yellow as a warning.
- **Given** the enrichment success rate drops below 60%, **When** the metric is displayed, **Then** it is highlighted in red and an alert is triggered per STR-027.
- **Given** the pipeline metrics have not updated in more than 25 hours, **When** the monitoring view is displayed, **Then** a banner states: "Metrics may be stale — last updated [timestamp]."

**Technical Notes**: Metrics collected by the Ingestion Agent and written to a metrics table. Dashboard reads from this table. No external monitoring service required for Phase 1.

---

## Story Summary

| Feature Group | Stories | Must Have | Should Have | Could Have |
|---|---|---|---|---|
| Data Ingestion | STR-001 to STR-005 | 5 | — | — |
| Enrichment Pipeline | STR-006 to STR-010 | 3 | 2 | — |
| Knowledge Layer | STR-011 to STR-013 | 3 | — | — |
| Roadmap Signal Synthesis | STR-014 to STR-015 | 1 | 1 | — |
| Roadmap Gap Detection | STR-016 to STR-017 | 2 | — | — |
| Lost Deal Analysis | STR-018 to STR-019 | 1 | 1 | — |
| Executive Insights | STR-020 to STR-021 | 2 | — | — |
| Web UI | STR-022 to STR-024 | 2 | 1 | — |
| Admin & Monitoring | STR-025 to STR-028 | 3 | 1 | — |
| **Total** | **28 stories** | **22** | **6** | **0** |
