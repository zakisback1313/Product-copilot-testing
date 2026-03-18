# Deployment Architecture — UNIT-01: Data Ingestion Service

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — Infrastructure Design

---

## Local Development Deployment (PoC)

```
Developer Workstation
|
|-- docker compose up
|
+------------------------------------------+
|  Docker Bridge Network: product-copilot  |
|                                          |
|  +--------------------+                  |
|  | product-copilot-   |                  |
|  | ingestion          |<-- Dockerfile:   |
|  |                    |    ingestion/    |
|  | - APScheduler      |    Dockerfile    |
|  | - JIRA connector   |                  |
|  | - SF connector     |  [no HTTP port]  |
|  | - KLAS connector   |                  |
|  | - Confluence conn. |                  |
|  | - GDrive connector |                  |
|  +--------+-----------+                  |
|           |                              |
|           | writes                       |
|           v                              |
|  +--------------------+                  |
|  | product-copilot-   |                  |
|  | postgres           |  port 5432       |
|  |                    |<---------+       |
|  | DB: product_copilot|         |       |
|  | Volume: postgres_  |         |       |
|  |         data       |         |       |
|  +--------------------+         |       |
|                                 |       |
|  +--------------------+         |       |
|  | product-copilot-   |         |       |
|  | api (UNIT-04)      |---------+       |
|  |                    |  port 8000      |
|  | FastAPI            |                 |
|  +--------------------+                 |
|                                         |
|  +--------------------+                 |
|  | product-copilot-   |                 |
|  | milvus (UNIT-03)   |  port 19530     |
|  | + etcd + minio     |                 |
|  | Volume: milvus_data|                 |
|  +--------------------+                 |
|                                         |
|  +--------------------+                 |
|  | product-copilot-   |                 |
|  | frontend (UNIT-05) |  port 3000      |
|  | React + Nginx      |                 |
|  +--------------------+                 |
|                                         |
+------------------------------------------+

Host mounts (bind):
  ./secrets/google-service-account.json
      --> /secrets/google-service-account.json (read-only, ingestion container)
```

---

## docker-compose.yml (UNIT-01 contribution)

> **Note**: This is the UNIT-01 contribution to the full `docker-compose.yml`. Services for other units (api, frontend, milvus) will be added in their respective infrastructure design stages. The complete `docker-compose.yml` is assembled in Code Generation.

```yaml
version: "3.9"

services:

  ingestion:
    build:
      context: .
      dockerfile: ingestion/Dockerfile
    image: product-copilot-ingestion
    container_name: product-copilot-ingestion
    restart: unless-stopped
    env_file:
      - .env
    volumes:
      - ./secrets/google-service-account.json:/secrets/google-service-account.json:ro
    depends_on:
      postgres:
        condition: service_healthy
    networks:
      - product-copilot-network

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

volumes:
  postgres_data:
  milvus_data:       # declared here; used by milvus service (added in UNIT-03)

networks:
  product-copilot-network:
    driver: bridge
```

---

## Startup Sequence

```
docker compose up
    |
    +-- postgres starts + health check passes
    |       (postgres_data volume mounted)
    |
    +-- ingestion starts (depends_on: postgres healthy)
    |       1. configure_logging() called
    |       2. create_db_engine() called
    |       3. Base.metadata.create_all(engine) — creates tables if not exist
    |       4. CustomerIdentityMap loaded from CSV
    |       5. APScheduler starts
    |       6. Daily job registered for INGESTION_SCHEDULE_HOUR
    |       7. Container stays running (scheduler.start() blocks main thread)
    |
    +-- api, frontend, milvus start (independent of ingestion)
```

---

## Manual Connector Trigger (PoC Developer Workflow)

To manually trigger a single connector during development without waiting for the schedule:

```bash
# Trigger full pipeline manually
docker compose exec ingestion python -m ingestion.cli run-all

# Trigger a single connector
docker compose exec ingestion python -m ingestion.cli run-connector --source JIRA_JSD

# Check source freshness
docker compose exec ingestion python -m ingestion.cli status
```

> **Note**: `ingestion/cli.py` is a thin Click CLI that wraps `IngestionOrchestrationService`. It is generated as part of Code Generation (UNIT-01).

---

## File Layout (Infrastructure-relevant files, UNIT-01)

```
product-copilot/                  # repo root
├── docker-compose.yml            # full compose file (assembled across all units)
├── .env.example                  # template — committed to git
├── .env                          # real credentials — gitignored
├── .gitignore                    # includes: .env, secrets/
├── secrets/                      # gitignored directory
│   └── google-service-account.json
│
└── ingestion/
    ├── Dockerfile                # ingestion container build
    └── ...                       # Python source (generated in Code Generation)
```

---

## Future K8s Notes (Post-PoC)

K8s deployment manifests are out of scope for PoC. When the time comes:

- Each `docker-compose` service maps to a K8s `Deployment`
- `.env` values map to K8s `ConfigMap` (non-sensitive) and `Secret` (credentials)
- Google service account key maps to a K8s `Secret` mounted as a volume
- `postgres_data` volume maps to a `PersistentVolumeClaim`
- APScheduler in the ingestion container maps to a K8s `CronJob` OR keeps the always-on `Deployment` with in-process scheduling (preferred — no job orchestration overhead)
