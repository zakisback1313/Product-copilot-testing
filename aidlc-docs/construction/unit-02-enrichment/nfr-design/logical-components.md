# Logical Components — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## Overview

UNIT-02 introduces 7 logical components. `LLMService` (LC-ENC-01) is a **shared module** placed at `llm/` in the monorepo root — it will also be consumed by UNIT-04 (Query API). All other components live in `enrichment/`.

---

## LC-ENC-01: LLMService (`llm/llm_service.py`)

**Shared module** — used by UNIT-02 (enrichment) and UNIT-04 (query synthesis).

**Responsibility**: Wraps Truefoundry API calls (OpenAI-compatible). Provides `complete()` and `get_embedding()` with built-in retry (DP-ENC-01) and 15s timeout (NFR-ENC-PERF-01).

**Interface**:
```python
class LLMService:
    def complete(self, prompt: str, max_tokens: int = 500, temperature: float = 0.0) -> str: ...
    def get_embedding(self, text: str) -> list[float]: ...
```

**NFR patterns applied**: DP-ENC-01 (retry), NFR-ENC-PERF-01 (timeout), SECURITY-12 (credentials from env)

---

## LC-ENC-02: SignalClassifier (`enrichment/classifiers/signal_classifier.py`)

**Responsibility**: Classifies a signal's `raw_text` into `BUG / ENHANCEMENT / SUPPORT / OTHER`. Enforces admin override protection (BR-ENC-012).

**Interface**:
```python
class SignalClassifier:
    def __init__(self, llm: LLMService): ...
    def classify(self, raw_text: str) -> ClassificationResult: ...
    def override(self, signal_id: UUID, new_label: str) -> None: ...
```

**Key behaviors**:
- Loads `classify.txt` prompt at init (TSD-ENC-04)
- Invalid LLM label → defaults to `OTHER`, `confidence_score=0.0` (BR-ENC-011)
- `override()` writes `confidence_score=1.0, is_human_override=True` — blocks future LLM re-classification (BR-ENC-012)

**NFR patterns applied**: DP-ENC-04 (singleton), DP-ENC-06 (redacted logging)

---

## LC-ENC-03: ProductMapper (`enrichment/classifiers/product_mapper.py`)

**Responsibility**: Maps a signal to a product area from the `PRODUCT_AREAS` env list. Uses fuzzy string matching for LLM response normalization.

**Interface**:
```python
class ProductMapper:
    def __init__(self, llm: LLMService): ...
    def map(self, raw_text: str) -> ProductMappingResult: ...
```

**Key behaviors**:
- Loads `PRODUCT_AREAS` env var at init; raises `ConfigurationError` if missing (BR-ENC-013)
- Loads `map_product.txt` prompt at init (TSD-ENC-04)
- LLM response normalized via `difflib.get_close_matches(cutoff=0.8)` (BR-ENC-014, TSD-ENC-06)
- No match above 80% → `product_area="OTHER"`

**NFR patterns applied**: DP-ENC-04 (singleton), DP-ENC-06 (redacted logging)

---

## LC-ENC-04: ThemeClusterer (`enrichment/clustering/theme_clusterer.py`)

**Responsibility**: Assigns a signal to the nearest theme cluster (cosine similarity) or creates a new cluster. Maintains centroid embeddings in PostgreSQL JSON. Runs deferred cluster labeling job.

**Interface**:
```python
class ThemeClusterer:
    def __init__(self, llm: LLMService, engine): ...
    def assign_or_create(self, signal_id: UUID, embedding: list[float]) -> UUID: ...
    def label_unlabeled_clusters(self) -> None: ...
```

**Key behaviors**:
- `get_embedding()` called before `assign_or_create()` in `_enrich_single_signal()`; embedding failure skips entire theme step (BR-ENC-018)
- Distance threshold from `THEME_CLUSTER_DISTANCE_THRESHOLD` env var (default `0.3`) (BR-ENC-015)
- Centroid update: online running mean (BR-ENC-016)
- New clusters get `"Theme-{6-char-hex}"` placeholder label (BR-ENC-017)
- `label_unlabeled_clusters()` called at end of each enrichment run (after per-signal loop)
- Centroid stored as JSON float array in PostgreSQL `theme_clusters` table (no Milvus in UNIT-02)

**NFR patterns applied**: DP-ENC-04 (singleton), DP-ENC-06 (redacted logging)

---

## LC-ENC-05: PersonaExtractor (`enrichment/extractors/persona_extractor.py`)

**Responsibility**: Extracts persona mentions and topic keywords from signal text.

**Interface**:
```python
class PersonaExtractor:
    def __init__(self, llm: LLMService): ...
    def extract(self, raw_text: str) -> tuple[list[str], list[str]]: ...
    # returns (personas, topics)
```

**Key behaviors**:
- Loads `extract_personas.txt` prompt at init
- Empty result stored as `[]` — still counts as successful extraction (BR-ENC-019)
- Persona strings stored as-is; no normalization to a fixed taxonomy (BR-ENC-020)

**NFR patterns applied**: DP-ENC-04 (singleton), DP-ENC-06 (redacted logging)

---

## LC-ENC-06: SentimentAnalyzer (`enrichment/analyzers/sentiment_analyzer.py`)

**Responsibility**: Determines sentiment label and score for a signal.

**Interface**:
```python
class SentimentAnalyzer:
    def __init__(self, llm: LLMService): ...
    def analyze(self, raw_text: str) -> SentimentResult: ...
```

**Key behaviors**:
- Loads `sentiment.txt` prompt at init
- Score clamped to `[-1.0, 1.0]` if LLM returns out-of-range value (BR-ENC-021)
- Parse failure → `sentiment_score=0.0`, `sentiment_label=NEUTRAL` (BR-ENC-021)

**NFR patterns applied**: DP-ENC-04 (singleton), DP-ENC-06 (redacted logging)

---

## LC-ENC-07: EnrichmentService (`enrichment/enrichment_service.py`)

**Responsibility**: Top-level orchestrator. Instantiates all components, runs per-signal enrichment loop, manages `EnrichmentRun` lifecycle, triggers cluster labeling job, sends failure alerts.

**Interface**:
```python
class EnrichmentService:
    def __init__(self, engine): ...
    def enrich_signals(self, signal_ids: list[UUID]) -> None: ...
```

**Key behaviors**:
- Instantiates all 6 components (LC-ENC-01 through LC-ENC-06) at `__init__()` (DP-ENC-04)
- Skips signals with `is_enriched=True` (BR-ENC-006)
- Single session per signal, committed once at end (DP-ENC-03)
- Per-step exception isolation (DP-ENC-05)
- Calls `label_unlabeled_clusters()` after per-signal loop completes
- Calls `AlertWebhookService.notify_stale()` on `FAILED` run (DP-ENC-07, NFR-ENC-ALERT-01)

**NFR patterns applied**: DP-ENC-03 through DP-ENC-07

---

## Component Integration Diagram

```
IngestionOrchestrationService
    |
    | enrich_signals(signal_ids)
    v
EnrichmentService (LC-ENC-07)
    |
    |-- LLMService (LC-ENC-01)   <-- shared with UNIT-04
    |       |-- complete()  [retry DP-ENC-01]
    |       |-- get_embedding()  [retry DP-ENC-01]
    |
    |-- SignalClassifier (LC-ENC-02)
    |       |-- classify(raw_text) --> LLMService.complete()
    |
    |-- ProductMapper (LC-ENC-03)
    |       |-- map(raw_text) --> LLMService.complete()
    |       |-- difflib fuzzy match (TSD-ENC-06)
    |
    |-- ThemeClusterer (LC-ENC-04)
    |       |-- assign_or_create(signal_id, embedding)
    |       |       |-- LLMService.get_embedding()
    |       |       |-- cosine distance -> PostgreSQL clusters
    |       |-- label_unlabeled_clusters() --> LLMService.complete()
    |
    |-- PersonaExtractor (LC-ENC-05)
    |       |-- extract(raw_text) --> LLMService.complete()
    |
    |-- SentimentAnalyzer (LC-ENC-06)
    |       |-- analyze(raw_text) --> LLMService.complete()
    |
    |-- AlertWebhookService  [reused from ingestion.alert]
    |-- get_logger()  [reused from ingestion.logging_config]
    |
    +-- PostgreSQL  [shared]
            |-- ingested_signals (read is_enriched, update is_enriched)
            |-- signal_classifications
            |-- signal_product_mappings
            |-- theme_clusters
            |-- signal_theme_assignments
            |-- signal_persona_extractions
            |-- signal_sentiment
            |-- enrichment_status
            |-- enrichment_runs
```

---

## Security Compliance Summary

| Rule | Component | Implementation |
|---|---|---|
| SECURITY-12 / BR-ENC-024 | LC-ENC-01, LC-ENC-03 | Credentials and config from env vars only; never hardcoded |
| SECURITY-03 / BR-ENC-025 | All LC-ENC-* | `get_logger()` from `ingestion.logging_config` — `SensitiveDataFilter` applied |
| SECURITY-15 / BR-ENC-026 | LC-ENC-07 | Per-step `try/except`; `sanitize_error()` strips stack traces and secrets; no unhandled exceptions |
