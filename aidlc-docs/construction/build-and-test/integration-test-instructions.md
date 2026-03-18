# Integration Test Instructions — Innovaccer Product Copilot

**Generated**: 2026-03-18

---

## Purpose

Validate that all 5 units work together correctly end-to-end:
- UNIT-01 ingestion writes signals to PostgreSQL
- UNIT-02 enrichment reads and classifies signals
- UNIT-03 indexes enriched signals into Milvus
- UNIT-04 API queries the knowledge layer and synthesises responses
- UNIT-05 frontend communicates with the API over HTTP

---

## Setup: Start All Services

```bash
# Start all backend infrastructure and services
docker compose up -d

# Wait for all services to be healthy (typically 30–60s)
docker compose ps

# Confirm API is responsive
curl http://localhost:8000/health
# Expected: {"status":"ok"}
```

---

## Scenario 1: Ingestion → Enrichment Pipeline (UNIT-01 → UNIT-02)

**Description**: Trigger a manual ingestion run and verify signals appear enriched in the database.

**Test Steps**:
```bash
# 1. Trigger ingestion for a single source (JIRA_JSD as example)
curl -X POST http://localhost:8000/ingestion/index/JIRA_JSD
# Expected: 202 Accepted {"status":"accepted"}

# 2. Wait for background task to complete (check logs)
docker compose logs api --tail=20

# 3. Verify raw signals written to PostgreSQL
docker compose exec postgres psql -U copilot -d product_copilot \
  -c "SELECT COUNT(*) FROM ingestion_runs WHERE source_name='JIRA_JSD';"
# Expected: count >= 1
```

**Expected Result**: At least one `ingestion_runs` row created for JIRA_JSD.

---

## Scenario 2: Enrichment → Knowledge Index (UNIT-02 → UNIT-03)

**Description**: After ingestion, verify enriched signals are indexed in Milvus.

**Test Steps**:
```bash
# 1. Check admin sources endpoint for indexing status
curl http://localhost:8000/admin/sources
# Expected: JSON array with source_name, status, record_count

# 2. Check pipeline metrics
curl http://localhost:8000/admin/metrics
# Expected: JSON with total_signals, total_documents, enrichment_rate, vector_count
```

**Expected Result**:
- `enrichment_rate` > 0 (some signals enriched)
- `vector_count` > 0 (vectors indexed in Milvus)

---

## Scenario 3: Query API End-to-End (UNIT-04)

**Description**: Submit a query and verify the full 9-step pipeline executes and returns a response.

**Test Steps**:
```bash
# Run the pre-written integration test
pytest tests/integration/test_query_api.py -v \
  --tb=short

# Or manually test with curl
curl -X POST http://localhost:8000/query/ \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the top feature requests this quarter?"}'
# Expected: 200 with {"response_text": "...", "citations": [...], "freshness_warnings": [...]}
```

**Expected Result**: HTTP 200, `response_text` non-empty.

---

## Scenario 4: Frontend → API Communication (UNIT-05)

**Description**: Verify the React SPA loads from the API container and API calls succeed.

**Test Steps**:
```bash
# 1. Confirm SPA is served at /
curl -I http://localhost:8000/
# Expected: HTTP 200, Content-Type: text/html

# 2. Open in browser
open http://localhost:8000/
# Expected: "Product Copilot" navbar, chat input visible

# 3. Open Admin page
open http://localhost:8000/admin
# Expected: Admin Dashboard with Sources, Metrics sections loaded

# 4. Submit a test query via browser UI
# Type: "What are the top requested features?"
# Expected: Response with sources displayed below the answer
```

**Expected Result**: Chat page renders, query returns a response with citation panel.

---

## Scenario 5: Admin Refresh Rate-Limit (UNIT-04 → UNIT-05)

**Description**: Verify the 10-minute rate limit on manual refresh is enforced.

**Test Steps**:
```bash
# First refresh — should succeed
curl -X POST http://localhost:8000/admin/sources/JIRA_JSD/refresh
# Expected: 202 {"status":"triggered"}

# Immediate second refresh — should be rate-limited
curl -X POST http://localhost:8000/admin/sources/JIRA_JSD/refresh
# Expected: 429 {"detail":"Rate limit exceeded..."}
```

**Expected Result**: Second call returns HTTP 429.

---

## Scenario 6: Input Validation (UNIT-04)

**Description**: Verify query validation rejects invalid inputs.

**Test Steps**:
```bash
# Empty query
curl -X POST http://localhost:8000/query/ \
  -H "Content-Type: application/json" \
  -d '{"query": ""}'
# Expected: 422 Unprocessable Entity

# Query over 500 chars
curl -X POST http://localhost:8000/query/ \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"$(python3 -c "print('a'*501)")\"}"
# Expected: 422 Unprocessable Entity

# Payload over 1MB
curl -X POST http://localhost:8000/query/ \
  -H "Content-Type: application/json" \
  -d "{\"query\": \"$(python3 -c "print('a'*1100000)")\"}"
# Expected: 413 Content Too Large
```

---

## Cleanup

```bash
docker compose down
# To also remove volumes (wipes DB + Milvus data):
docker compose down -v
```

---

## Logs Reference

```bash
# API logs (query pipeline, startup, errors)
docker compose logs api -f

# Ingestion scheduler logs
docker compose logs ingestion -f

# All service logs
docker compose logs -f
```
