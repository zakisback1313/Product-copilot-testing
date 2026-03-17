# Personas — Innovaccer Product Copilot

**Generated**: 2026-03-17
**Phase**: INCEPTION — User Stories

---

## Overview

The Product Copilot serves 4 primary human personas and 2 system actor personas. Each human persona has distinct goals, workflows, and AI tool proficiency levels that shape how they interact with the Copilot.

---

## Human Personas

---

### PERSONA-01: Product Leader

| Field | Detail |
|---|---|
| **Name** | Product Leader (VP / Director of Product) |
| **Priority** | P0 |
| **Example Role** | VP of Product Management, Director of Product Strategy |

**Goals**
- Make fast, evidence-backed roadmap decisions without manually synthesizing signals
- Understand what customers are asking for vs. what is planned
- Quickly identify where product gaps are creating churn or lost deals
- Get a clear picture of roadmap health across all product areas

**Key Questions Asked to Copilot**
- "What are the top customer-requested enhancements for RCM this quarter?"
- "Are there product gaps driving customer escalations that aren't on the roadmap?"
- "What signals suggest we should reprioritize Feature X?"

**Typical Workflow**
1. Opens Copilot web app before roadmap review meetings
2. Runs synthesis queries across JSD + Jira Ideas to identify top signals
3. Uses gap detection to verify planned vs. demanded features
4. Exports or screenshots insights to share with stakeholders

**Pain Points**
- Manual aggregation of signals from multiple tools (JIRA, KLAS, Salesforce) takes hours
- Difficult to distinguish noise from genuine product demand
- No single view of "what customers want" vs. "what we're building"

**Tech Proficiency with AI Tools**
- Moderate — comfortable with AI chat interfaces, familiar with prompt-based querying
- Does not need to understand the underlying data pipeline
- Expects concise, structured responses with clear citations

---

### PERSONA-02: Product Manager

| Field | Detail |
|---|---|
| **Name** | Product Manager |
| **Priority** | P0 |
| **Example Role** | Senior PM, Associate PM managing a product area |

**Goals**
- Deep-dive into customer signals for their specific product area
- Identify feature gaps, bugs vs. enhancements, and recurring themes
- Support roadmap planning with data-backed prioritization arguments
- Analyze lost deals to understand competitive and product gaps

**Key Questions Asked to Copilot**
- "Cluster all JSD tickets for Care Management from the last 6 months into themes."
- "Which KLAS complaints map to items already on the roadmap vs. unplanned?"
- "Analyze lost deals for the RCM space and surface the top 3 product gaps."

**Typical Workflow**
1. Queries Copilot for signal synthesis on their assigned product area weekly
2. Uses enrichment outputs (bug/enhancement classification) to prepare for sprint planning
3. Validates roadmap gap analysis before quarterly business reviews
4. References Copilot insights when writing PRDs or updating Jira Ideas

**Pain Points**
- JSD tickets are inconsistently labeled — hard to separate bugs from feature requests
- KLAS verbatims are noisy and require manual reading
- No easy way to trace a customer complaint back to an existing Jira Idea

**Tech Proficiency with AI Tools**
- High — comfortable with complex natural-language queries
- Familiar with Jira, Confluence, and other product tooling
- Expects the Copilot to handle ambiguous queries gracefully and ask for clarification

---

### PERSONA-03: Product Strategy / Ops

| Field | Detail |
|---|---|
| **Name** | Product Strategy / Ops Analyst |
| **Priority** | P0 |
| **Example Role** | Product Ops Manager, Strategic Planning Analyst |

**Goals**
- Synthesize cross-product VOC signals into strategic narratives
- Prepare executive-ready insight reports on demand
- Monitor competitive pressure signals and investment themes
- Track QoQ trends in customer complaints and product gaps

**Key Questions Asked to Copilot**
- "Generate a QoQ comparison of top customer complaint themes across all products."
- "What investment signals are emerging from recent KLAS and deal data?"
- "Summarize rising risk areas for executive review this month."

**Typical Workflow**
1. Runs broad cross-product queries monthly for executive briefing preparation
2. Uses executive insight generation to create QoQ summaries
3. Monitors roadmap gap trends over time
4. Collaborates with Product Leaders to validate strategic narratives before board presentations

**Pain Points**
- Strategic synthesis requires pulling from 4–5 different tools and documents
- QoQ trend analysis is entirely manual today — no automated tracking
- Executive summaries require heavy formatting effort after raw data collection

**Tech Proficiency with AI Tools**
- High — power user; comfortable running multi-step queries and iterating on prompts
- Expects the Copilot to support broad, multi-product queries (not just per-product)
- Values structured, presentation-ready output formatting

---

### PERSONA-04: Executive Leadership

| Field | Detail |
|---|---|
| **Name** | Executive Leader |
| **Priority** | P0 |
| **Example Role** | CPO, CEO, SVP of Product, Board-level stakeholder |

**Goals**
- On-demand, concise synthesis of competitive pressure, customer risks, and investment signals
- Spot-check roadmap health before board meetings or investor reviews
- Quickly understand top product risks and QoQ trend shifts
- Minimal time investment — needs fast, reliable answers

**Key Questions Asked to Copilot**
- "What are the top 3 rising risk areas across the product portfolio this quarter?"
- "Brief me on competitive pressure signals for Care Management."
- "What customer investment signals should we be tracking right now?"

**Typical Workflow**
1. Accesses Copilot ad hoc — typically before a key meeting or decision point
2. Asks broad, strategic questions expecting concise, cited responses
3. Shares insights directly with leadership team or board
4. Does not iterate deeply — expects first response to be high quality

**Pain Points**
- Currently relies on manually-prepared briefings that take days to produce
- No consistent format for competitive or risk intelligence
- Insights often lack citations, making it hard to trust or share

**Tech Proficiency with AI Tools**
- Low to Moderate — comfortable with simple chat queries
- Expects short, structured responses (not long walls of text)
- Strongly values source citations for credibility

---

## System Actor Personas

---

### PERSONA-05: Data Admin

| Field | Detail |
|---|---|
| **Name** | Data Admin / Integration Engineer |
| **Priority** | P0 (system actor) |
| **Example Role** | IT integration engineer, data platform engineer |

**Goals**
- Configure and maintain data source connections (JIRA, Salesforce, KLAS, Confluence, Google Drive)
- Monitor ingestion pipeline health and data freshness
- Manage the customer identity crosswalk (Salesforce ↔ JSD mapping)
- Ensure daily refresh runs successfully across all sources

**Typical Actions**
- Adds/updates data source credentials and connection parameters
- Reviews ingestion logs for errors or stale data
- Triggers manual refreshes when needed
- Updates the customer identity mapping document

**Tech Proficiency**
- High — technically proficient; comfortable with APIs, environment configs, and log monitoring
- Does not use the Copilot chat interface; interacts via admin/config UI or CLI

---

### PERSONA-06: Ingestion Agent

| Field | Detail |
|---|---|
| **Name** | Ingestion Agent (Automated System Actor) |
| **Priority** | P0 (system actor) |
| **Type** | Automated pipeline component — not a human |

**Role**
- Executes scheduled daily data pulls from all configured sources
- Runs enrichment pipeline (classification, mapping, clustering, sentiment)
- Indexes enriched data into the vector store (pgvector / Milvus)
- Updates freshness metadata per source after each successful run
- Logs errors and notifies on failures

**Interactions**
- Triggered by scheduler (daily cadence)
- Reads source credentials from environment/secrets manager
- Writes to vector store and relational database
- Updates freshness tracking metadata

---

## Persona-to-Use-Case Mapping

| Persona | Roadmap Signal Synthesis | Roadmap Gap Detection | Lost Deal Analysis | Executive Insights | Ingestion Config | Admin & Monitoring |
|---|---|---|---|---|---|---|
| Product Leader | Primary | Primary | Secondary | Consumer | — | — |
| Product Manager | Primary | Primary | Primary | — | — | — |
| Strategy / Ops | Secondary | Secondary | Secondary | Primary | — | — |
| Executive | — | Secondary | Secondary | Primary | — | — |
| Data Admin | — | — | — | — | Primary | Primary |
| Ingestion Agent | — | — | — | — | — | Primary (automated) |
