# Shared Infrastructure — Product Copilot

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design (UNIT-01)

---

## Overview

The following infrastructure services are shared across multiple units. They are defined once and referenced by all units that depend on them.

---

## Shared Services

| Service | Image | Units | Purpose |
|---|---|---|---|
| PostgreSQL | `postgres:15-alpine` | UNIT-01, UNIT-02, UNIT-03, UNIT-04, UNIT-05 | Metadata store — ingestion runs, enrichment state, document index |
| Milvus | `milvusdb/milvus:v2.4-latest` | UNIT-01, UNIT-02, UNIT-03, UNIT-04, UNIT-05 | Vector store — document embeddings and ANN search; shared with API and all units |

> **UNIT-04 infrastructure change**: `product-copilot-knowledge` (port 8001, defined in UNIT-03) has been **removed**. Its logic now runs inside `product-copilot-api` (port 8000) via direct Python imports. `KNOWLEDGE_SERVICE_URL` default updated from `http://knowledge:8001` to `http://api:8000`. Knowledge indexing endpoint path updated to `/ingestion/index/{source_name}`.

---

## PostgreSQL (Shared)

**Container**: `product-copilot-postgres`
**Image**: `postgres:15-alpine`
**Database**: `product_copilot` (single DB; units use separate table namespaces)

**Table ownership by unit**:
| Table | Owner Unit | Description |
|---|---|---|
| `ingested_signals` | UNIT-01 | Raw signals from JIRA JSD, KLAS, Salesforce |
| `ingested_documents` | UNIT-01 | Raw documents from Confluence, Google Drive, JIRA IPD |
| `ingestion_runs` | UNIT-01 | Connector run audit trail |
| `source_freshness` | UNIT-03 | Last-refresh timestamp and staleness flag per source |
| `signal_classifications` | UNIT-02 | Signal type classification (BUG/ENHANCEMENT/SUPPORT/OTHER) |
| `signal_product_mappings` | UNIT-02 | Product area assignment per signal |
| `theme_clusters` | UNIT-02 | Theme cluster centroids (JSON) and labels |
| `signal_theme_assignments` | UNIT-02 | Signal → theme cluster mapping |
| `signal_persona_extractions` | UNIT-02 | Extracted personas and topics per signal |
| `signal_sentiment` | UNIT-02 | Sentiment label and score per signal |
| `enrichment_status` | UNIT-02 | Per-signal enrichment status (COMPLETE/PARTIAL/FAILED) |
| `enrichment_runs` | UNIT-02 | Enrichment pipeline run audit trail |
| `indexing_status` | UNIT-03 | Per-record Milvus indexing state (PENDING/INDEXED/FAILED) |
| `freshness_runs` | UNIT-03 | Append-only audit log of all source refresh events |
| ~~`query_sessions`~~ | ~~UNIT-04~~ | **Removed** — session history is in-memory only per STR-024 (no DB persistence for PoC) |

**Schema management**: SQLAlchemy `Base.metadata.create_all(engine)` called at each service startup. Tables are created if they do not exist; no migration framework for PoC.

---

## Milvus (Shared)

**Container**: `product-copilot-milvus`
**Image**: `milvusdb/milvus:v2.4-latest` (Milvus standalone)
**Ports**: `19530` (gRPC SDK), `9091` (HTTP health check)

**Collection ownership by unit**:
| Collection | Owner Unit | Description |
|---|---|---|
| `documents_index` | UNIT-03 | Paragraph-level document chunk embeddings for RAG retrieval |
| `signals_index` | UNIT-03 | Enriched signal embeddings with metadata fields |

**Milvus standalone dependencies** (included in docker-compose):
- `etcd` — metadata storage for Milvus
- `minio` — object storage for Milvus segments

> **Note**: Milvus standalone mode bundles etcd and minio into the compose setup. These are internal to Milvus and not directly accessed by application services.

---

## Shared docker-compose Fragment

The full `docker-compose.yml` at repo root combines contributions from all units. The shared infrastructure fragment:

```yaml
  postgres:
    image: postgres:15-alpine
    container_name: product-copilot-postgres
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - product-copilot-network

  etcd:
    image: quay.io/coreos/etcd:v3.5.5
    container_name: product-copilot-etcd
    restart: unless-stopped
    environment:
      ETCD_AUTO_COMPACTION_MODE: revision
      ETCD_AUTO_COMPACTION_RETENTION: "1000"
      ETCD_QUOTA_BACKEND_BYTES: "4294967296"
      ETCD_SNAPSHOT_COUNT: "50000"
    command: etcd -advertise-client-urls=http://etcd:2379 -listen-client-urls http://0.0.0.0:2379
    volumes:
      - etcd_data:/etcd
    networks:
      - product-copilot-network

  minio:
    image: minio/minio:RELEASE.2023-03-13T19-46-17Z
    container_name: product-copilot-minio
    restart: unless-stopped
    environment:
      MINIO_ACCESS_KEY: minioadmin
      MINIO_SECRET_KEY: minioadmin
    command: minio server /minio_data --console-address ":9001"
    volumes:
      - minio_data:/minio_data
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 30s
      timeout: 20s
      retries: 3
    networks:
      - product-copilot-network

  milvus:
    image: milvusdb/milvus:v2.4-latest
    container_name: product-copilot-milvus
    restart: unless-stopped
    command: ["milvus", "run", "standalone"]
    environment:
      ETCD_ENDPOINTS: etcd:2379
      MINIO_ADDRESS: minio:9000
    ports:
      - "19530:19530"
      - "9091:9091"
    volumes:
      - milvus_data:/var/lib/milvus
    depends_on:
      - etcd
      - minio
    networks:
      - product-copilot-network

volumes:
  postgres_data:
  etcd_data:
  minio_data:
  milvus_data:

networks:
  product-copilot-network:
    driver: bridge
```
