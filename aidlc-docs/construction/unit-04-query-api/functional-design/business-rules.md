# Business Rules — UNIT-04: Query API + LLM Integration

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Section 1: Query Input Rules

### BR-Q01 — Query Length Constraint
- Query text MUST be between 1 and 500 characters (inclusive).
- Blank-only input (whitespace) MUST be rejected with HTTP 400.
- Leading and trailing whitespace MUST be stripped before processing.
- **Enforcement**: Pydantic `QueryRequest` validator.

### BR-Q02 — Optional Filter Passthrough
- `product_area` and `date_range` are optional.
- If `product_area` is omitted, search is executed without product area filtering.
- If `date_range` is omitted, no date filter is applied to retrieval.
- If only `start_date` is provided in `date_range`, `end_date` defaults to today.

### BR-Q03 — No Request Caching
- Every `POST /query` request MUST trigger a fresh retrieval + LLM synthesis cycle.
- Previously synthesized responses MUST NOT be served from any cache.
- **Rationale**: STR-020 — executive brief must reflect latest ingested data.

---

## Section 2: Query Routing Rules

### BR-QR01 — LLM-Based Intent Required
- The `QueryRouter` MUST call the LLM Service to classify query intent before dispatching to a handler.
- Keyword-only routing is NOT permitted (per Q1=A answer).

### BR-QR02 — Low-Confidence Routing Fallback
- If the LLM classification returns confidence < 0.5 or fails to parse:
  - Use case MUST be set to `UNKNOWN`.
  - A clarification response MUST be returned to the user (HTTP 200).
  - The query MUST NOT be dispatched to any handler.

### BR-QR03 — Routing Log Confidentiality
- Intent classification results (use_case, confidence, reasoning) MUST be logged at DEBUG level only.
- Query text MUST NOT be logged at INFO level or above.
- **Rationale**: SECURITY-03 — avoid logging user-submitted content.

---

## Section 3: LLM Synthesis Rules

### BR-LLM01 — Citation Constraint (Anti-Hallucination)
- The LLM MUST be instructed in every synthesis prompt: "Only reference and cite content from the provided numbered context chunks. Do not include any external facts, statistics, or claims not present in the context."
- LLM responses that introduce external facts violate this rule and MUST be detected by citation validation (see BR-C01).

### BR-LLM02 — Context Format
- Retrieved search results MUST be passed to the LLM as individual user turns in chat format (one turn per chunk), each prefixed with its citation number (e.g., `[1] <chunk content>`).
- Maximum of 20 chunks (`SYNTHESIS_TOP_K = 20`) MUST be passed.

### BR-LLM03 — Prompt Template Required
- Every use case MUST have a corresponding Jinja2 template in `llm/prompts/`.
  - `roadmap_synthesis.j2`
  - `gap_detection.j2`
  - `lost_deal_analysis.j2`
  - `executive_insights.j2`
  - `intent_classification.j2` (for router)
- Missing template at startup MUST be treated as a fatal error (service fails to start).

### BR-LLM04 — LLM Unavailability Response
- If the LLM Service returns a timeout, connection error, or non-2xx response:
  - Return HTTP 200 with: `"Unable to process your query at this time. Please try again later."`
  - Citations list MUST be empty.
  - Error MUST be logged at ERROR level with exception details.

### BR-LLM05 — Empty Results Handling
- If the knowledge service returns 0 search results:
  - The LLM synthesis step MUST be skipped entirely.
  - Return HTTP 200 with a use-case-appropriate "no data" message.
  - Citations list MUST be empty.

---

## Section 4: Citation Rules

### BR-C01 — All Cited Sources Must Be Validated
- Before including any citation in the response, the Citation Engine MUST verify each `source_id` exists in the database.
- Deleted sources MUST be included in the citations list with `available = False` and display text `"[Source no longer available]"`.
- Ghost citations (LLM-hallucinated source IDs not in the database) MUST be removed from the response.

### BR-C02 — Every Factual Response Must Have Citations
- Any `QueryResponse` generated from actual data MUST include at least one citation.
- A response with `citations = []` is only valid for: no-results responses, LLM-unavailable responses, and clarification prompts.

### BR-C03 — Sources Section Mandatory
- Every response with at least one citation MUST include a formatted `sources_section` string.
- The sources section format: numbered list with source type, ID, title, and date.

---

## Section 5: Freshness Rules

### BR-F01 — Staleness Threshold
- A data source is considered stale if `now() - last_refresh_timestamp > 24 hours`.
- Stale sources present in search results MUST generate a `FreshnessWarning` in the response.

### BR-F02 — Freshness Label Logic
```
if any cited source is stale:
    freshness_label = "Some sources may be stale"
else:
    freshness_label = "Up to date"
```

### BR-F03 — Warning Message Format
- Each `FreshnessWarning.warning_message` MUST follow this format:
  `"{SOURCE_NAME} data last updated {timestamp} UTC ({N}h ago)"`
- Example: `"KLAS data last updated 2026-03-16 10:00 UTC (26h ago)"`

---

## Section 6: Use-Case-Specific Rules

### BR-UC01 — Roadmap Synthesis: Unclassified Signal Footnote
- If any signals are in `unclassified` status for the queried product area and date range:
  - Their count MUST be excluded from synthesis.
  - A footnote MUST be appended: `"{N} signals excluded pending classification review."`

### BR-UC02 — Gap Detection: Ambiguous Query Clarification
- If the Gap Detection query does not specify a product area (AND the query is a broad "show all gaps" request with no product area in the `product_area` filter):
  - The LLM MUST ask: `"Which product area would you like me to analyze for roadmap gaps?"`
  - This is returned as a Copilot clarification response (HTTP 200, empty citations).

### BR-UC02b — Gap Detection: Source of Truth Hierarchy
- Jira Ideas (JIRA_IPD) is the authoritative source for roadmap planning status.
- PRD documents from Confluence are supplementary context ONLY.
- If a PRD covers a demand but no Jira Idea does: the gap MUST be flagged as `"unconfirmed in roadmap (no Jira Idea)"`.

### BR-UC02c — Gap Detection: Gap Count Pagination
- If more than 10 gaps are identified for "show all gaps" queries:
  - Only the top 10 (by demand signal count) MUST be included in the response.
  - A note MUST be appended: `"Showing 10 of {N} gaps — ask for more to see the rest."`

### BR-UC03 — Lost Deal Analysis: Minimum Data Disclaimer
- If Salesforce lost deal count for the queried scope is less than 3:
  - Proceed with synthesis but MUST include: `"Limited deal data available ({N} deals). Findings may not be statistically significant."`
- If count is 0:
  - Return early: `"Lost deal analysis requires Salesforce data, which is currently unavailable or empty. Contact your Data Admin."`

### BR-UC03b — Lost Deal Analysis: Competitor Mention
- If the query mentions a competitor by name:
  - The LLM MUST search for that competitor name in available Salesforce loss reasons and KLAS data.
  - The response MUST include a caveat: `"Competitive signal detection is best-effort from available data. Coverage may be incomplete."`

### BR-UC04 — Executive Insights: Section Coverage
- The brief MUST include three named sections: "Top 3 Risk Areas", "Key Competitive Pressures", "Emerging Investment Signals".
- Sections with no supporting data MUST display: `"Insufficient data available for this insight."` — they MUST NOT be omitted.

### BR-UC04b — QoQ Theme Trends: Growth Threshold
- A theme growing by more than 25% QoQ MUST be flagged as `"Rising risk"` with the growth percentage.
- A theme new in the current quarter (not present in prior quarter) MUST be flagged as `"New theme this quarter"`.
- A quarter with fewer than 30 days of data MUST be noted: `"Partial data — trend may not be representative."`

---

## Section 7: Admin Service Rules

### BR-A01 — Manual Refresh Rate Limit
- A source MUST NOT be manually triggered more than once within any rolling 10-minute window.
- Rate limit state MUST be tracked in-memory (resets on restart — acceptable for PoC).
- Rate-limited trigger MUST return HTTP 429 with the remaining wait time in seconds.

### BR-A02 — Source Ordering in Admin List
- Sources in `GET /admin/sources` MUST be returned in this order:
  1. FAILED sources (last run failed) first
  2. Remaining sources sorted by `freshness_timestamp` ascending (stalest first)

### BR-A03 — Error Details in Admin Responses
- Error summaries in `AdminSourceStatus.error_summary` MUST NOT include:
  - Internal stack traces
  - Database connection strings
  - API keys or credentials
- Errors MUST be summarized as: `"[Stage] failure at [timestamp]: [brief message]"`

### BR-A04 — Enrichment Success Rate Warning Thresholds
- `enrichment_success_rate_pct < 80%`: flag as WARNING (yellow) in metrics response.
- `enrichment_success_rate_pct < 60%`: flag as CRITICAL (red) in metrics response.
- Include `alert_level` field in `PipelineMetrics`: `"ok"` | `"warning"` | `"critical"`.

### BR-A05 — Classification Override Immutability
- Once a human override is applied to a signal (`has_human_override = True`), automated re-classification MUST NOT overwrite the label.
- A second manual override on the same signal IS permitted (updates the override).

### BR-A06 — Override Label Validation
- `new_label` in `ClassificationOverrideRequest` MUST be one of: `"Bug"`, `"Enhancement"`, `"Configuration/Support"`.
- Any other value MUST return HTTP 422 Unprocessable Entity.

---

## Section 8: Security Rules (UNIT-04 Applicable)

### BR-SEC01 — HTTP Security Headers (SECURITY-04)
- All responses MUST include:
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains`
  - `Content-Security-Policy: default-src 'self'`

### BR-SEC02 — Request Body Size Limit (SECURITY-05)
- Maximum request body size: 1 MB.
- Requests exceeding this limit MUST be rejected with HTTP 413.

### BR-SEC03 — CORS Policy (SECURITY-08)
- CORS allowed origins MUST be loaded from env var `ALLOWED_ORIGINS` (comma-separated list).
- Wildcard origin (`*`) is NOT permitted.

### BR-SEC04 — Global Error Handler (SECURITY-15)
- All unhandled exceptions MUST be caught by the global error handler.
- Responses for unhandled errors MUST return: `{"error": "An unexpected error occurred."}` — no internal details.
- Exception details (including stack trace) MUST be logged server-side at ERROR level.

### BR-SEC05 — No Credential Logging
- API keys, tokens, and secrets MUST NEVER appear in any log entry.
- `StructuredLoggingMiddleware` MUST log: request method, path (without query params), response status, and duration only.
