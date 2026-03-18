# Deployment Architecture — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Container Topology (Updated for UNIT-02)

```
+--------------------------------------------------+
|  product-copilot-ingestion (Docker container)    |
|                                                  |
|  ingestion/main.py  (entry point)                |
|    |                                             |
|    +-- APScheduler (daily cron)                  |
|    |                                             |
|    +-- IngestionOrchestrationService             |
|    |     +-- JIRAConnector                       |
|    |     +-- SalesforceConnector                 |
|    |     +-- KLASConnector                       |
|    |     +-- ConfluenceConnector                 |
|    |     +-- GoogleDriveConnector                |
|    |     |                                       |
|    |     +-- EnrichmentService  <-- UNIT-02      |
|    |           +-- LLMService (llm/)             |
|    |           +-- SignalClassifier              |
|    |           +-- ProductMapper                 |
|    |           +-- ThemeClusterer                |
|    |           +-- PersonaExtractor              |
|    |           +-- SentimentAnalyzer             |
|    |           +-- AlertWebhookService (reused)  |
|    |                                             |
|    +-- IngestionScheduler                        |
|                                                  |
|  Modules: db/, ingestion/, enrichment/, llm/     |
+--------------------------------------------------+
         |                          |
         | DATABASE_URL             | HTTPS
         v                          v
+------------------+    +---------------------------+
| product-copilot  |    | Truefoundry LLM API       |
| -postgres        |    | (external)                |
|                  |    | /v1/chat/completions      |
| Tables:          |    | /v1/embeddings            |
| UNIT-01 tables   |    +---------------------------+
| UNIT-02 tables:  |
|  signal_class... |
|  signal_product..|
|  theme_clusters  |
|  signal_theme... |
|  signal_persona..|
|  signal_sentim...|
|  enrichment_stat.|
|  enrichment_runs |
+------------------+

+--------------------------------------------------+
|  product-copilot-milvus  (shared, UNIT-03+)      |
|  [not used by UNIT-02]                           |
+--------------------------------------------------+

# Future containers (not yet built):
# product-copilot-api     (UNIT-04)
# product-copilot-frontend (UNIT-05)
```

---

## Call Sequence: Ingestion → Enrichment

```
Trigger: APScheduler daily cron OR CLI run-all

IngestionOrchestrationService.run_all()
  |
  for each connector (JIRA, Salesforce, KLAS, Confluence, GDrive):
  |   result = connector.run()   --> fetches from external sources
  |   if result.status in (SUCCESS, PARTIAL) and result.new_record_ids:
  |       EnrichmentService.enrich_signals(result.new_record_ids)
  |           |
  |           create_enrichment_run()
  |           for each signal_id:
  |               _enrich_single_signal(signal, run_id)
  |                   LLMService.complete()  --> Truefoundry API (x4)
  |                   LLMService.get_embedding() --> Truefoundry API (x1)
  |                   write steps to PostgreSQL (signal_classifications, etc.)
  |           label_unlabeled_clusters()
  |               LLMService.complete()  --> Truefoundry API (per new cluster)
  |           finalize_enrichment_run()
  |               alert on FAILED --> ALERT_WEBHOOK_URL (if set)
  |
  _update_source_freshness()
```

---

## Updated `docker-compose.yml` Fragment (Ingestion Service)

The ingestion service definition in `docker-compose.yml` is updated to copy enrichment modules:

```yaml
  ingestion:
    build:
      context: .
      dockerfile: ingestion/Dockerfile
    container_name: product-copilot-ingestion
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./secrets:/secrets:ro
    depends_on:
      postgres:
        condition: service_healthy
    networks:
      - product-copilot-network
```

The Dockerfile (updated) copies `enrichment/` and `llm/` in addition to UNIT-01 modules — no compose changes beyond what's already there. The `env_file: .env` directive passes all enrichment env vars automatically.

---

## Environment Variables — Combined Reference (UNIT-01 + UNIT-02)

| Variable | Unit | Required | Default |
|---|---|---|---|
| `DATABASE_URL` | Shared | Yes | — |
| `LOG_LEVEL` | Shared | No | `INFO` |
| `ALERT_WEBHOOK_URL` | Shared | No | — |
| `INGESTION_SCHEDULE_HOUR` | UNIT-01 | No | `2` |
| `CONNECTOR_CONNECT_TIMEOUT` | UNIT-01 | No | `10` |
| `CONNECTOR_READ_TIMEOUT` | UNIT-01 | No | `30` |
| `TRUEFOUNDRY_BASE_URL` | UNIT-02/04 | Yes | — |
| `TRUEFOUNDRY_API_KEY` | UNIT-02/04 | Yes | — |
| `TRUEFOUNDRY_MODEL` | UNIT-02/04 | No | `claude-sonnet-4-6` |
| `TRUEFOUNDRY_EMBEDDING_MODEL` | UNIT-02 | Yes | — |
| `PRODUCT_AREAS` | UNIT-02 | Yes | — |
| `THEME_CLUSTER_DISTANCE_THRESHOLD` | UNIT-02 | No | `0.3` |
