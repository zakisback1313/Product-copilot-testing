# Domain Entities — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## Overview

UNIT-02 uses **separate tables per enrichment type** (Q3=B). Each enrichment step writes to its own table, keyed by `signal_id`. This allows partial enrichment results to be stored independently and queried by step.

---

## Entity: SignalClassification

Stores the Bug/Enhancement/Support classification for each signal (COMP-07, STR-006).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `signal_type` | Enum | Yes | `BUG`, `ENHANCEMENT`, `SUPPORT`, `OTHER` |
| `confidence_score` | Float | No | 0.0–1.0 LLM confidence estimate |
| `raw_llm_response` | Text | No | Raw LLM output for debugging (truncated to 500 chars) |
| `classified_at` | DateTime | Yes | UTC timestamp when classification was written |

**Primary key**: `signal_id` (one classification per signal).

---

## Entity: SignalProductMapping

Stores the product area assignment for each signal (COMP-08, STR-007).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `product_area` | String | Yes | Product area label from `PRODUCT_AREAS` env list |
| `confidence_score` | Float | No | 0.0–1.0 LLM confidence estimate |
| `classified_at` | DateTime | Yes | UTC timestamp |

**Primary key**: `signal_id`.

---

## Entity: ThemeCluster

Represents a discovered theme cluster. Centroids stored in PostgreSQL as JSON (no Milvus dependency for UNIT-02). (COMP-09, STR-008)

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Primary key |
| `label` | String | Yes | Human-readable theme label (LLM-generated or user-assigned) |
| `centroid_embedding` | JSON | Yes | Float array — mean of all member signal embeddings |
| `signal_count` | Integer | Yes | Number of signals currently assigned to this cluster |
| `created_at` | DateTime | Yes | When cluster was first created |
| `updated_at` | DateTime | Yes | When centroid was last recomputed |

**Clustering threshold**: configurable via `THEME_CLUSTER_DISTANCE_THRESHOLD` env var (cosine distance; default 0.3). If no cluster centroid is within threshold, a new cluster is created.

---

## Entity: SignalThemeAssignment

Maps each signal to its assigned ThemeCluster (COMP-09, STR-008).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `cluster_id` | UUID | Yes | FK to `theme_clusters.id` |
| `distance_score` | Float | No | Cosine distance to cluster centroid at assignment time |
| `assigned_at` | DateTime | Yes | UTC timestamp |

**Primary key**: `signal_id` (one cluster assignment per signal at a time).

---

## Entity: SignalPersonaExtraction

Stores persona and user-type mentions extracted from each signal (COMP-10, STR-009).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `personas` | JSON | Yes | List of extracted persona strings (e.g., `["Clinical Nurse", "Admin"]`) |
| `topics` | JSON | No | List of extracted topic keywords |
| `extracted_at` | DateTime | Yes | UTC timestamp |

**Primary key**: `signal_id`.

---

## Entity: SignalSentiment

Stores sentiment analysis results for each signal (COMP-11, STR-010).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `sentiment_label` | Enum | Yes | `POSITIVE`, `NEGATIVE`, `NEUTRAL`, `MIXED` |
| `sentiment_score` | Float | Yes | -1.0 (most negative) to 1.0 (most positive) |
| `analyzed_at` | DateTime | Yes | UTC timestamp |

**Primary key**: `signal_id`.

---

## Entity: EnrichmentStatus

Tracks the overall enrichment status and per-step outcomes for each signal. Enables partial enrichment tracking (Q5=B).

| Field | Type | Required | Description |
|---|---|---|---|
| `signal_id` | UUID | Yes | FK to `ingested_signals.id` (primary key) |
| `overall_status` | Enum | Yes | `COMPLETE`, `PARTIAL`, `PENDING`, `FAILED` |
| `completed_steps` | JSON | Yes | List of step names that succeeded (e.g., `["classification", "product_mapping"]`) |
| `failed_steps` | JSON | No | List of step names that failed with error reason |
| `enriched_at` | DateTime | No | UTC timestamp when enrichment was last attempted |
| `attempt_count` | Integer | Yes | Number of enrichment attempts (for retry tracking), default 1 |

**Primary key**: `signal_id`.

---

## Entity: EnrichmentRun

Audit trail for each enrichment pipeline execution.

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | UUID | Yes | Primary key |
| `triggered_by` | Enum | Yes | `INGESTION_PUSH`, `SCHEDULED` |
| `source_name` | String | No | Which connector triggered this run (for INGESTION_PUSH) |
| `started_at` | DateTime | Yes | Run start time |
| `completed_at` | DateTime | No | Run end time (null if still running) |
| `status` | Enum | Yes | `RUNNING`, `SUCCESS`, `PARTIAL`, `FAILED` |
| `signals_attempted` | Integer | No | Total signals processed in this run |
| `signals_complete` | Integer | No | Signals fully enriched |
| `signals_partial` | Integer | No | Signals partially enriched |
| `signals_failed` | Integer | No | Signals where all steps failed |

---

## Enumerations

### SignalType
```
BUG          — Defect, bug report, breakage complaint
ENHANCEMENT  — Feature request, improvement suggestion
SUPPORT      — General support question, how-to request
OTHER        — Cannot be categorized as above
```

### SentimentLabel
```
POSITIVE — Positive customer sentiment
NEGATIVE — Negative customer sentiment
NEUTRAL  — Neutral or factual statement
MIXED    — Conflicting positive and negative signals
```

### EnrichmentOverallStatus
```
PENDING  — Not yet enriched (initial state)
COMPLETE — All 5 enrichment steps succeeded
PARTIAL  — Some steps succeeded, some failed
FAILED   — All steps failed
```

### EnrichmentRunStatus
```
RUNNING  — Enrichment run currently executing
SUCCESS  — All attempted signals fully enriched
PARTIAL  — Some signals partially enriched
FAILED   — Run-level failure (e.g., LLM service unavailable)
```

---

## Entity Relationships

```
RawSignal (1) -----> (1) SignalClassification
RawSignal (1) -----> (1) SignalProductMapping
RawSignal (1) -----> (1) SignalThemeAssignment ----> ThemeCluster
RawSignal (1) -----> (1) SignalPersonaExtraction
RawSignal (1) -----> (1) SignalSentiment
RawSignal (1) -----> (1) EnrichmentStatus

EnrichmentRun (1) -----> (many) RawSignals processed in that run

ThemeCluster (1) -----> (many) SignalThemeAssignment
```

**Note**: `RawDocument` records from UNIT-01 (Confluence, Google Drive, JIRA IPD) are **not enriched** in UNIT-02. Enrichment applies to signals only (JSD tickets, KLAS verbatims, Salesforce opportunities). Documents are indexed directly by UNIT-03.
