# Business Logic Model — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Functional Design

---

## 1. Enrichment Trigger Flow (Push from Ingestion, Q1=A)

`IngestionOrchestrationService` calls `EnrichmentService` after each successful connector run:

```
IngestionOrchestrationService.run_all():
    for each connector:
        result = run_connector(connector)
        if result.status in (SUCCESS, PARTIAL) and result.new_record_ids:
            enrichment_service.enrich_signals(result.new_record_ids)
```

`EnrichmentService.enrich_signals(signal_ids)`:
```
enrich_signals(signal_ids: list[UUID]):
    run_id = create_enrichment_run(triggered_by=INGESTION_PUSH)
    signals = fetch_signals_by_ids(signal_ids)

    for signal in signals:
        _enrich_single_signal(signal, run_id)

    finalize_enrichment_run(run_id)
```

---

## 2. Per-Signal Enrichment Flow (Q2=A: 1 record at a time, Q5=B: partial allowed)

```
_enrich_single_signal(signal: RawSignal, run_id: UUID):
    completed_steps = []
    failed_steps = []

    # Step 1: Classification (COMP-07)
    try:
        classification = classifier.classify(signal.raw_text)
        write SignalClassification(signal_id, classification)
        completed_steps.append("classification")
    except Exception as exc:
        log WARNING; failed_steps.append({"step": "classification", "error": str(exc)})

    # Step 2: Product Mapping (COMP-08)
    try:
        product_area = product_mapper.map(signal.raw_text)
        write SignalProductMapping(signal_id, product_area)
        completed_steps.append("product_mapping")
    except Exception as exc:
        log WARNING; failed_steps.append({"step": "product_mapping", "error": str(exc)})

    # Step 3: Theme Clustering (COMP-09)
    try:
        embedding = llm_service.get_embedding(signal.raw_text)
        cluster_id = theme_clusterer.assign_or_create(signal.id, embedding)
        write SignalThemeAssignment(signal_id, cluster_id)
        completed_steps.append("theme_clustering")
    except Exception as exc:
        log WARNING; failed_steps.append({"step": "theme_clustering", "error": str(exc)})

    # Step 4: Persona Extraction (COMP-10)
    try:
        personas, topics = persona_extractor.extract(signal.raw_text)
        write SignalPersonaExtraction(signal_id, personas, topics)
        completed_steps.append("persona_extraction")
    except Exception as exc:
        log WARNING; failed_steps.append({"step": "persona_extraction", "error": str(exc)})

    # Step 5: Sentiment Analysis (COMP-11)
    try:
        sentiment = sentiment_analyzer.analyze(signal.raw_text)
        write SignalSentiment(signal_id, sentiment)
        completed_steps.append("sentiment_analysis")
    except Exception as exc:
        log WARNING; failed_steps.append({"step": "sentiment_analysis", "error": str(exc)})

    # Determine overall status and mark signal as enriched (BR-ENC-005)
    overall_status = COMPLETE if not failed_steps else (PARTIAL if completed_steps else FAILED)
    write EnrichmentStatus(signal_id, overall_status, completed_steps, failed_steps)
    update RawSignal.is_enriched = True  <-- always set True after attempt
```

---

## 3. SignalClassifier Logic (COMP-07, STR-006)

```
classify(raw_text: str) -> ClassificationResult:
    prompt = load_prompt("classify.txt")
    response = llm_service.complete(
        prompt=prompt.format(text=raw_text),
        max_tokens=100
    )
    label = parse_label(response)  # extract BUG / ENHANCEMENT / SUPPORT / OTHER
    confidence = parse_confidence(response)  # if present in response
    return ClassificationResult(signal_type=label, confidence_score=confidence)
```

Override logic (STR-015 — Review and override classification):
- Admin can call `classifier.override(signal_id, new_label)` via Admin API
- Override writes a new `SignalClassification` record with `confidence_score=1.0` and marks it as human-verified
- Override is stored; LLM re-classification does NOT overwrite human overrides

---

## 4. ProductMapper Logic (COMP-08, STR-007)

```
map(raw_text: str) -> ProductMappingResult:
    product_areas = load_product_areas()  # from PRODUCT_AREAS env var
    prompt = load_prompt("map_product.txt")
    response = llm_service.complete(
        prompt=prompt.format(text=raw_text, areas=", ".join(product_areas)),
        max_tokens=100
    )
    product_area = parse_product_area(response, product_areas)
    # If LLM returns a value not in the list, default to "OTHER"
    return ProductMappingResult(product_area=product_area)

load_product_areas() -> list[str]:
    raw = os.environ.get("PRODUCT_AREAS", "")
    if not raw:
        raise ConfigurationError("PRODUCT_AREAS env var is required")
    return [p.strip() for p in raw.split(",") if p.strip()]
```

---

## 5. ThemeClusterer Logic (COMP-09, STR-008)

```
assign_or_create(signal_id: UUID, embedding: list[float]) -> UUID:
    clusters = load_all_clusters()  # from theme_clusters table

    if not clusters:
        # No clusters yet — bootstrap first cluster
        return create_new_cluster(embedding, label=None)  # label assigned later

    # Find nearest cluster by cosine similarity
    nearest_cluster, distance = find_nearest(embedding, clusters)
    threshold = float(os.environ.get("THEME_CLUSTER_DISTANCE_THRESHOLD", 0.3))

    if distance <= threshold:
        # Assign to existing cluster; update centroid (running mean)
        update_centroid(nearest_cluster.id, embedding)
        return nearest_cluster.id
    else:
        # Too dissimilar — create new cluster
        new_cluster = create_new_cluster(embedding, label=None)
        return new_cluster.id

update_centroid(cluster_id: UUID, new_embedding: list[float]):
    cluster = get_cluster(cluster_id)
    n = cluster.signal_count
    # Running mean: new_centroid = (old_centroid * n + new_embedding) / (n + 1)
    new_centroid = [(c * n + e) / (n + 1) for c, e in zip(cluster.centroid_embedding, new_embedding)]
    cluster.centroid_embedding = new_centroid
    cluster.signal_count = n + 1
    cluster.updated_at = now()

create_new_cluster(embedding: list[float], label: str | None) -> ThemeCluster:
    # Label is None initially; LLM-generated label assigned in a deferred labeling job
    cluster = ThemeCluster(
        id=uuid4(),
        label=label or f"Theme-{uuid4().hex[:6]}",
        centroid_embedding=embedding,
        signal_count=1,
    )
    save(cluster)
    return cluster
```

**Cluster label generation** (background job, not per-signal):
```
label_unlabeled_clusters():
    # Periodically run to assign meaningful labels to new clusters
    clusters = get_clusters_with_default_label()
    for cluster in clusters:
        sample_signals = get_sample_signals_for_cluster(cluster.id, limit=5)
        prompt = load_prompt("label_cluster.txt")
        label = llm_service.complete(
            prompt.format(signals=[s.raw_text for s in sample_signals]),
            max_tokens=50
        )
        cluster.label = label
        save(cluster)
```

---

## 6. PersonaExtractor Logic (COMP-10, STR-009)

```
extract(raw_text: str) -> tuple[list[str], list[str]]:
    prompt = load_prompt("extract_personas.txt")
    response = llm_service.complete(
        prompt=prompt.format(text=raw_text),
        max_tokens=200
    )
    personas = parse_list(response, key="personas")   # e.g., ["Clinical Nurse", "Admin"]
    topics   = parse_list(response, key="topics")     # e.g., ["reporting", "login"]
    return personas, topics
```

---

## 7. SentimentAnalyzer Logic (COMP-11, STR-010)

```
analyze(raw_text: str) -> SentimentResult:
    prompt = load_prompt("sentiment.txt")
    response = llm_service.complete(
        prompt=prompt.format(text=raw_text),
        max_tokens=100
    )
    label = parse_sentiment_label(response)    # POSITIVE / NEGATIVE / NEUTRAL / MIXED
    score = parse_sentiment_score(response)    # -1.0 to 1.0
    return SentimentResult(sentiment_label=label, sentiment_score=score)
```

---

## 8. LLM Service Interface (COMP-13, `llm/llm_service.py`)

Shared module used by UNIT-02 (enrichment) and UNIT-04 (query synthesis). Generated in UNIT-02's code generation as the first consumer.

```
LLMService:
    base_url = TRUEFOUNDRY_BASE_URL (env)
    api_key  = TRUEFOUNDRY_API_KEY (env)
    model    = TRUEFOUNDRY_MODEL (env, default "claude-sonnet-4-6")

    complete(prompt: str, max_tokens: int = 500, temperature: float = 0.0) -> str:
        POST {base_url}/v1/chat/completions
        headers: Authorization: Bearer {api_key}
        body: {model, messages: [{role: user, content: prompt}], max_tokens, temperature}
        returns: response.choices[0].message.content

    get_embedding(text: str) -> list[float]:
        POST {base_url}/v1/embeddings
        body: {model: embedding_model, input: text}
        returns: response.data[0].embedding
        # embedding_model from TRUEFOUNDRY_EMBEDDING_MODEL env var
```

---

## 9. Enrichment Run Finalization

```
finalize_enrichment_run(run_id: UUID):
    run = get_run(run_id)
    statuses = count_enrichment_statuses_for_run(run_id)

    run.completed_at = now()
    run.signals_attempted = statuses.total
    run.signals_complete  = statuses.complete_count
    run.signals_partial   = statuses.partial_count
    run.signals_failed    = statuses.failed_count

    if statuses.failed_count == statuses.total:
        run.status = FAILED
    elif statuses.partial_count > 0 or statuses.failed_count > 0:
        run.status = PARTIAL
    else:
        run.status = SUCCESS

    save(run)
    log INFO "EnrichmentRun {run_id} complete: {statuses}"
```
