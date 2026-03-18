# Services — Innovaccer Product Copilot

**Generated**: 2026-03-18
**Phase**: INCEPTION — Application Design

Services are the orchestration layer that coordinate multiple components to fulfil end-to-end workflows.

---

## SVC-01: IngestionOrchestrationService

**File**: `ingestion/orchestration_service.py`

**Purpose**: Orchestrates the complete data pipeline — from connector execution through enrichment and vector indexing — for a single ingestion run.

**Responsibilities**:
- Invoke each connector script (COMP-01 through COMP-05) in sequence
- On connector success: pass records to EnrichmentService (SVC-02)
- On connector failure: log error, mark source stale, continue with remaining connectors
- After all connectors complete: trigger knowledge indexing via KnowledgeIndexingService (SVC-03)
- Write overall run summary to `ingestion_runs` table
- Notify FreshnessTracker (COMP-16) of each source completion

**Orchestration Flow**:
```
IngestionOrchestrationService.run()
    for each connector:
        result = connector.run()
        if success:
            EnrichmentService.process(result.records)
        else:
            log_error(); mark_stale(source)
    KnowledgeIndexingService.index_all_pending()
    FreshnessTracker.record_refresh(all sources)
    write_run_summary()
```

**Interfaces**:
- Called by: COMP-06 (IngestionScheduler) — daily or on manual trigger
- Calls: COMP-01–05 (connectors), SVC-02 (EnrichmentService), SVC-03 (KnowledgeIndexingService), COMP-16 (FreshnessTracker)

---

## SVC-02: EnrichmentService

**File**: `enrichment/enrichment_service.py`

**Purpose**: Orchestrates the full enrichment pipeline for a batch of ingested records — classification → product mapping → clustering → persona extraction → sentiment analysis.

**Responsibilities**:
- Accept a batch of raw ingested records (signals or documents)
- Run enrichment steps in dependency order:
  1. COMP-07: Bug/Enhancement Classification
  2. COMP-08: Product Mapping
  3. COMP-09: Theme Clustering
  4. COMP-10: Persona Extraction
  5. COMP-11: Sentiment Analysis
- Write all enrichment results to `enrichment_metadata` table
- Track enrichment success/failure rate per batch
- Handle LLM unavailability gracefully: mark records as "pending enrichment" and queue for retry

**Orchestration Flow**:
```
EnrichmentService.process(records)
    classified = Classifier.classify_batch(records)
    mapped = ProductMapper.map_batch(classified)
    clustered = ThemeClusterer.cluster(mapped)
    persona_tagged = PersonaExtractor.extract_batch(clustered)
    sentiment_scored = SentimentAnalyzer.analyze_batch(persona_tagged)
    write_to_db(sentiment_scored)
    track_metrics()
```

**Interfaces**:
- Called by: SVC-01 (IngestionOrchestrationService)
- Calls: COMP-07, COMP-08, COMP-09, COMP-10, COMP-11

---

## SVC-03: KnowledgeIndexingService

**File**: `knowledge/indexing_service.py`

**Purpose**: Manages the indexing of all enriched records into the Milvus vector store, ensuring consistency between the relational database and vector index.

**Responsibilities**:
- Read all enriched-but-not-yet-indexed records from `enrichment_metadata`
- Call MilvusIndexer (COMP-14) to generate embeddings and insert into Milvus
- Handle re-indexing when source records are updated (delete old vector, insert new)
- Write indexing batch status to `indexing_status` table
- Expose indexing health stats to AdminService (SVC-05)

**Orchestration Flow**:
```
KnowledgeIndexingService.index_all_pending()
    pending = get_pending_records()
    for batch in chunk(pending, size=100):
        MilvusIndexer.index_signals(batch.signals)
        MilvusIndexer.index_documents(batch.documents)
        write_indexing_status(batch)
```

**Interfaces**:
- Called by: SVC-01 (IngestionOrchestrationService)
- Calls: COMP-14 (MilvusIndexer), COMP-13 (LLMService for embeddings)

---

## SVC-04: QueryOrchestrationService

**File**: `api/query/query_service.py`

**Purpose**: Orchestrates the end-to-end query lifecycle — routing, retrieval, synthesis, citation, and freshness annotation.

**Responsibilities**:
- Accept a validated query request from the API layer
- Route to the appropriate use case handler via QueryRouter (COMP-18)
- Coordinate retrieval (COMP-12), LLM synthesis (COMP-13), citation building (COMP-15), and freshness warnings (COMP-16)
- Enforce the 30-second response SLA: timeout LLM calls if threshold exceeded; return partial response with timeout notice
- Validate that LLM response contains only cited content (no uncited claims)
- Return fully assembled QueryResponse to the API layer

**Orchestration Flow**:
```
QueryOrchestrationService.handle(query_request)
    use_case = QueryRouter.route(query_request.text)
    handler = get_handler(use_case)
    results = HybridSearchEngine.search(query, filters)
    llm_response = LLMService.synthesize(prompt, results, use_case)
    citations = CitationEngine.build_citations(results)
    freshness = FreshnessTracker.get_all_freshness()
    return assemble_response(llm_response, citations, freshness)
```

**Interfaces**:
- Called by: COMP-17 (FastAPI Application) via `/query` endpoint
- Calls: COMP-12, COMP-13, COMP-15, COMP-16, COMP-18

---

## SVC-05: AdminService

**File**: `api/admin/admin_service.py`

*(See COMP-19 in components.md — AdminService functions both as a component and a service for admin operations.)*

**Additional Orchestration Responsibilities**:
- Coordinate manual refresh trigger: validate rate limit → call IngestionOrchestrationService.run_source() → return result
- Assemble pipeline health metrics from multiple sources: `ingestion_runs` table + `enrichment_metadata` stats + MilvusIndexer.get_collection_stats()

**Interfaces**:
- Called by: COMP-17 (FastAPI Application) via `/admin/*` endpoints
- Calls: SVC-01 (for manual refresh), COMP-14 (for Milvus stats), COMP-16 (for freshness data)
