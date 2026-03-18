# Deployment Architecture — UNIT-03: Knowledge Layer

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## docker-compose Service — `knowledge`

Add to `docker-compose.yml`:

```yaml
  knowledge:
    build:
      context: .
      dockerfile: docker/Dockerfile.knowledge
    container_name: product-copilot-knowledge
    restart: unless-stopped
    env_file:
      - .env
    environment:
      MILVUS_HOST: milvus
      MILVUS_PORT: 19530
    ports: []   # internal only — no host port mapping
    depends_on:
      postgres:
        condition: service_healthy
      milvus:
        condition: service_started
    networks:
      - product-copilot-network
```

---

## docker-compose Service Update — `ingestion`

Add `KNOWLEDGE_SERVICE_URL` to the ingestion service environment and add `knowledge` to its `depends_on`:

```yaml
  ingestion:
    # ... existing config ...
    environment:
      KNOWLEDGE_SERVICE_URL: http://knowledge:8001
    depends_on:
      postgres:
        condition: service_healthy
      knowledge:
        condition: service_started
```

---

## Container Topology

```
product-copilot-network (bridge)
│
├── product-copilot-postgres   :5432  (shared PostgreSQL)
│
├── product-copilot-etcd       :2379  (Milvus internal)
├── product-copilot-minio      :9000  (Milvus internal)
├── product-copilot-milvus     :19530 :9091  (vector store)
│
├── product-copilot-ingestion  (no host port)
│   ├── ingestion/     (UNIT-01 connectors + scheduler)
│   ├── enrichment/    (UNIT-02 enrichment pipeline)
│   ├── llm/           (shared LLM service)
│   ├── db/            (shared SQLAlchemy base)
│   │
│   └── POST http://knowledge:8001/index/{source_name}
│       └─────────────────────────────────────────────────────────────┐
│                                                                      │
├── product-copilot-knowledge  :8001 (internal only)  ◄───────────────┘
│   ├── knowledge/main.py      (FastAPI entry point)
│   ├── knowledge/indexer.py   (MilvusIndexer — connects to milvus:19530)
│   ├── knowledge/search.py    (HybridSearchEngine — Milvus ANN + PostgreSQL ILIKE)
│   ├── knowledge/citation_engine.py  (CitationEngine — PostgreSQL reads)
│   ├── knowledge/freshness_tracker.py (FreshnessTracker — PostgreSQL read/write)
│   ├── knowledge/indexing_service.py (KnowledgeIndexingService — orchestrator)
│   ├── llm/           (shared LLM service — embedding calls to Truefoundry)
│   ├── ingestion/     (reused for logging_config + alert)
│   └── db/            (shared SQLAlchemy base)
│       ├── CREATE tables: indexing_status, source_freshness, freshness_runs
│       └── Milvus: CREATE collections signals_index, documents_index
│
└── product-copilot-api  :8000 (UNIT-04 — not yet built)
    └── GET/POST http://knowledge:8001/*  (search, citations, freshness, stats)
```

---

## Network Communication Summary

| Source Container | Target | Endpoint | Direction |
|---|---|---|---|
| `product-copilot-ingestion` | `product-copilot-knowledge` | `POST /index/{source_name}` | Ingestion → Knowledge |
| `product-copilot-api` (UNIT-04) | `product-copilot-knowledge` | `POST /search` | API → Knowledge |
| `product-copilot-api` (UNIT-04) | `product-copilot-knowledge` | `POST /citations` | API → Knowledge |
| `product-copilot-api` (UNIT-04) | `product-copilot-knowledge` | `GET /freshness[/{source}]` | API → Knowledge |
| `product-copilot-api` (UNIT-04) | `product-copilot-knowledge` | `GET /stats` | API → Knowledge |
| `product-copilot-knowledge` | `product-copilot-milvus` | gRPC :19530 | Knowledge → Milvus |
| `product-copilot-knowledge` | `product-copilot-postgres` | TCP :5432 | Knowledge → Postgres |
| `product-copilot-knowledge` | Truefoundry API (external) | HTTPS | Knowledge → External |

---

## Startup Sequence

```
1. postgres      → healthy (pg_isready passes)
2. etcd + minio  → started
3. milvus        → started (depends on etcd, minio)
4. knowledge     → started (depends on postgres, milvus)
   └── connections.connect(host="milvus", port=19530)
   └── Base.metadata.create_all(engine)  — creates 3 PostgreSQL tables
   └── MilvusIndexer.__init__()          — creates signals_index, documents_index if not exist
   └── uvicorn listening on :8001
5. ingestion     → started (depends on postgres, knowledge)
6. api           → started (UNIT-04, depends on knowledge)
7. frontend      → started (UNIT-05, depends on api)
```

---

## Updated `shared-infrastructure.md` Changes

The shared infrastructure document requires two corrections from UNIT-03:

1. **Collection names**: replace placeholder names with actual UNIT-03 names:
   - `document_embeddings` → `documents_index`
   - `signal_embeddings` → `signals_index`

2. **PostgreSQL table ownership**: transfer `source_freshness` from UNIT-01 to UNIT-03; add `indexing_status` and `freshness_runs` as UNIT-03 tables.
