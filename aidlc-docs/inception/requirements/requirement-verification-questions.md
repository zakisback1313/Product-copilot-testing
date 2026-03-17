# Requirements Clarification Questions — Innovaccer Product Copilot

Please answer each question by filling in the letter choice after the `[Answer]:` tag.
If no option matches, choose the last option (Other) and describe your preference.
Let me know when you're done.

---

## Section 1: Scope & MVP

## Question 1
Which use cases are in scope for Phase 1 MVP? (Select all that apply or choose the closest option)

A) Pre-Call Customer Intelligence only
B) Pre-Call Intelligence + Roadmap Signal Synthesis
C) Pre-Call Intelligence + Roadmap Signal Synthesis + Roadmap Gap Detection
D) All 6 use cases (Pre-Call, Roadmap Synthesis, Gap Detection, Competitive Brief, Lost Deal Analysis, Executive Insights)
E) Other (please describe after [Answer]: tag below)

[Answer]:E (Roadmap Synthesis, Gap Detection, Lost Deal Analysis, Executive Insights)

---

## Question 2
Which data sources are in scope for Phase 1 MVP?

A) JIRA (IPD + JSD) only — start minimal
B) JIRA (IPD + JSD) + Mindtickle transcripts
C) JIRA (IPD + JSD) + Mindtickle + Confluence/PRDs
D) All sources listed in the PR/FAQ (JIRA, Mindtickle, KLAS, Confluence, Salesforce, Release Notes, Roadmap docs)
E) Other (please describe after [Answer]: tag below)

[Answer]:E (Salesforce, JIRA, KLAS, Confluence for Release Notes and PRDs, Google drive for Long Term Roadmap, User Guides and PRSM )

---

## Section 2: User Experience / Interface

## Question 3
What is the primary user interface for the Copilot in Phase 1?

A) Slack bot only (as mentioned in PR/FAQ)
B) Web application (browser-based chat UI)
C) Both Slack bot and web application
D) API only (no UI — consumed by other internal tools)
E) Other (please describe after [Answer]: tag below)

[Answer]:B

---

## Question 4
How should users authenticate to the Copilot?

A) Innovaccer SSO / existing identity provider (e.g., Okta, Azure AD)
B) Google Workspace login
C) No authentication required (internal network only)
D) Other (please describe after [Answer]: tag below)

[Answer]: C

---

## Section 3: Technology Stack

## Question 5
What is the preferred AI/LLM backend for the Copilot?

A) Anthropic Claude (Claude API)
B) OpenAI GPT-4 / GPT-4o
C) AWS Bedrock (managed, multi-model)
D) Open-source model (self-hosted, e.g., Llama, Mistral)
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Question 6
What is the preferred backend programming language / framework?

A) Python (FastAPI or Flask)
B) Node.js (Express or NestJS)
C) Java / Spring Boot
D) No preference — choose what's best for an AI/RAG system
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Question 7
What vector database / search infrastructure should be used for the knowledge layer?

A) AWS OpenSearch (managed, already used at Innovaccer)
B) Pinecone (managed vector DB)
C) Weaviate (open-source, self-hosted)
D) pgvector (PostgreSQL extension — simpler stack)
E) Other (please describe after [Answer]: tag below)

[Answer]: D

---

## Section 4: Deployment & Infrastructure

## Question 8
Where should this system be deployed?

A) AWS (Innovaccer's primary cloud)
B) GCP
C) Azure
D) On-premises / private cloud
E) Other (please describe after [Answer]: tag below)

[Answer]: currently at local

---

## Question 9
What is the expected containerization / deployment approach?

A) Docker + Kubernetes (EKS / GKE)
B) AWS ECS / Fargate (managed containers)
C) AWS Lambda (serverless)
D) No preference — choose what fits the architecture
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section 5: Data & Privacy

## Question 10
Does the Copilot need to handle PII (Personally Identifiable Information) or PHI (Protected Health Information)?

A) Yes — customer data includes PHI (healthcare context), must be HIPAA-compliant
B) Yes — PII only (names, emails), standard data protection needed
C) No — all data is anonymized / aggregated before ingestion
D) Unsure — needs assessment during data mapping
E) Other (please describe after [Answer]: tag below)

[Answer]: no

---

## Question 11
What is the data retention policy for ingested source data?

A) Retain indefinitely (keep all historical data)
B) Rolling window — retain last 12 months
C) Rolling window — retain last 6 months
D) Configurable per data source
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section 6: Non-Functional Requirements

## Question 12
What is the acceptable response latency for Copilot queries?

A) Under 5 seconds (near real-time feel)
B) 5–15 seconds (acceptable for complex synthesis)
C) Up to 30 seconds (fine for heavy analysis queries)
D) No strict requirement — correctness over speed
E) Other (please describe after [Answer]: tag below)

[Answer]: C

---

## Question 13
What is the expected initial user load?

A) Less than 20 concurrent users (pilot — product leadership only)
B) 20–100 concurrent users (expanded product + strategy team)
C) 100–500 concurrent users (org-wide rollout)
D) Unknown — design for elastic scaling
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Section 7: Team & Delivery

## Question 14
Who will own the engineering build?

A) Internal Innovaccer engineering team
B) External / contracted development team
C) AI-assisted auto-build (Claude Code / Claude Agents per PR/FAQ use case 8)
D) Hybrid — internal team + AI-assisted code generation
E) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Question 15
What is the target timeline for Phase 1 MVP delivery?

A) Less than 4 weeks (urgent pilot)
B) 4–8 weeks
C) 8–12 weeks
D) 3–6 months
E) Other (please describe after [Answer]: tag below)

[Answer]: today 

---

## Section 8: Security Extension

## Question 16
Should security extension rules be enforced for this project?

A) Yes — enforce all SECURITY rules as blocking constraints (recommended for production-grade applications)
B) No — skip all SECURITY rules (suitable for PoCs, prototypes, and experimental projects)
C) Other (please describe after [Answer]: tag below)

[Answer]: A
