# Unit of Work Story Map — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Units Generation

All 28 user stories mapped to their implementing unit.

---

## UNIT-01: Data Ingestion Service

| Story | Title | Priority |
|---|---|---|
| STR-001 | Configure JIRA data source connection | Must Have |
| STR-002 | Configure Salesforce data source connection | Must Have |
| STR-003 | Configure KLAS data source (web scraping or export) | Must Have |
| STR-004 | Configure Confluence data source connections | Must Have |
| STR-005 | Configure Google Drive data source connections | Must Have |
| STR-026 | Manually trigger data refresh for a specific source | Must Have |
| STR-027 | Receive alerts when ingestion run fails | Must Have |

**Unit 1 story count**: 7 (7 Must Have)

---

## UNIT-02: Enrichment Pipeline

| Story | Title | Priority |
|---|---|---|
| STR-006 | Automatically classify JSD tickets as Bug/Enhancement/Support | Must Have |
| STR-007 | Map each signal to a product area | Must Have |
| STR-008 | Cluster semantically similar signals into themes | Must Have |
| STR-009 | Extract personas and topics referenced in signals | Should Have |
| STR-010 | Run sentiment analysis on customer feedback signals | Should Have |
| STR-015 | Review and override bug/enhancement classification | Should Have |

**Unit 2 story count**: 6 (3 Must Have, 3 Should Have)

---

## UNIT-03: Knowledge Layer

| Story | Title | Priority |
|---|---|---|
| STR-011 | Index enriched signals and documents into hybrid search store | Must Have |
| STR-012 | Display data freshness indicators on Copilot responses | Must Have |
| STR-013 | Include source citations in every Copilot response | Must Have |

**Unit 3 story count**: 3 (3 Must Have)

---

## UNIT-04: Query API + LLM Integration

| Story | Title | Priority |
|---|---|---|
| STR-014 | Query synthesized view of JSD and KLAS signals (UC-01 Roadmap Signal Synthesis) | Must Have |
| STR-016 | Ask whether a customer demand is planned on the roadmap (UC-02 Gap Detection) | Must Have |
| STR-017 | View summary of all roadmap gaps for a product area | Must Have |
| STR-018 | Analyze recent lost deals for a product area (UC-03 Lost Deal Analysis) | Must Have |
| STR-019 | View lost deal trends over time | Should Have |
| STR-020 | Generate on-demand executive insight brief (UC-04 Executive Insights) | Must Have |
| STR-021 | Query QoQ complaint theme trends and rising risk areas | Must Have |

**Unit 4 story count**: 7 (6 Must Have, 1 Should Have)

---

## UNIT-05: Web UI + Admin Dashboard

| Story | Title | Priority |
|---|---|---|
| STR-022 | Web-based chat interface for natural-language queries | Must Have |
| STR-023 | Display citations in readable format | Must Have |
| STR-024 | View and revisit previous queries within a session | Should Have |
| STR-025 | View ingestion status and data freshness per source | Must Have |
| STR-028 | View pipeline health metrics | Should Have |

**Unit 5 story count**: 5 (3 Must Have, 2 Should Have)

---

## Coverage Summary

| Unit | Stories | Must Have | Should Have | Coverage |
|---|---|---|---|---|
| UNIT-01 Data Ingestion | 7 | 7 | 0 | STR-001–005, STR-026–027 |
| UNIT-02 Enrichment Pipeline | 6 | 3 | 3 | STR-006–010, STR-015 |
| UNIT-03 Knowledge Layer | 3 | 3 | 0 | STR-011–013 |
| UNIT-04 Query API + LLM | 7 | 6 | 1 | STR-014, STR-016–021 |
| UNIT-05 Web UI + Admin | 5 | 3 | 2 | STR-022–025, STR-028 |
| **Total** | **28** | **22** | **6** | All stories assigned |

All 28 stories from `stories.md` are assigned. No unassigned stories.
