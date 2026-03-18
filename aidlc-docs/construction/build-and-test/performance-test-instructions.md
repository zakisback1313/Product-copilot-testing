# Performance Test Instructions — Innovaccer Product Copilot

**Generated**: 2026-03-18

---

## Performance Requirements (from NFR documents)

| Metric | Target | Source |
|---|---|---|
| Query response time (P95) | < 30s | NFR-API-P01, QUERY_OVERALL_TIMEOUT_SEC |
| LLM call timeout | < 15s | NFR-API-P02, LLM_TIMEOUT_SEC |
| Admin dashboard load | < 2s | NFR-UI-P01 |
| Frontend initial load (SPA) | < 3s | NFR-UI-P02 |
| Concurrent query users | 10 | NFR-API-P03 (PoC scope) |

---

## Prerequisites

Services running via Docker Compose:

```bash
docker compose up -d
curl http://localhost:8000/health
```

Install a lightweight HTTP load testing tool:

```bash
# Option A: k6 (recommended)
# https://k6.io/docs/get-started/installation/
# Windows: choco install k6 or download from k6.io/releases

# Option B: wrk (Linux/macOS)
brew install wrk

# Option C: Apache Bench (built-in on macOS/Linux)
ab -V
```

---

## Test 1: Health Endpoint Baseline

Confirm the API process itself is healthy before load testing queries.

```bash
# 100 requests, 10 concurrent
ab -n 100 -c 10 http://localhost:8000/health
# Expected: 0 failed requests, mean response time < 50ms
```

---

## Test 2: Admin Sources Endpoint (No LLM)

```bash
ab -n 50 -c 5 http://localhost:8000/admin/sources
# Expected: 0 failed requests, mean response time < 500ms
```

---

## Test 3: Query Endpoint — Sequential (Single User)

Measure single-user query latency to establish a baseline.

```bash
# k6 script: tests/performance/query_single_user.js
cat > /tmp/query_single_user.js << 'EOF'
import http from 'k6/http'
import { check, sleep } from 'k6'

export const options = {
  vus: 1,
  iterations: 5,
}

export default function () {
  const payload = JSON.stringify({ query: 'What are the top feature requests this quarter?' })
  const params = { headers: { 'Content-Type': 'application/json' } }
  const res = http.post('http://localhost:8000/query/', payload, params)
  check(res, {
    'status is 200': (r) => r.status === 200,
    'response time < 30s': (r) => r.timings.duration < 30000,
    'has response_text': (r) => JSON.parse(r.body).response_text !== undefined,
  })
  sleep(2)
}
EOF

k6 run /tmp/query_single_user.js
```

**Expected**: All checks pass. P95 response time < 30,000ms.

---

## Test 4: Query Endpoint — Concurrent Load (10 Users)

```bash
cat > /tmp/query_concurrent.js << 'EOF'
import http from 'k6/http'
import { check, sleep } from 'k6'

export const options = {
  vus: 10,
  duration: '60s',
}

export default function () {
  const payload = JSON.stringify({ query: 'What are the top feature requests this quarter?' })
  const params = { headers: { 'Content-Type': 'application/json' } }
  const res = http.post('http://localhost:8000/query/', payload, params)
  check(res, {
    'status is 200 or 504': (r) => r.status === 200 || r.status === 504,
    'response time < 35s': (r) => r.timings.duration < 35000,
  })
  sleep(5)
}
EOF

k6 run /tmp/query_concurrent.js
```

**Expected**: Error rate < 10%. P95 < 35s (AbortController timeout is 35s on the frontend).

> **Note**: The PoC is designed for single-worker Uvicorn (`--workers 1`). Under concurrent load, queries will queue rather than fail. For higher concurrency, scale to multiple workers or deploy behind a load balancer.

---

## Test 5: Frontend SPA Load Time

```bash
# Using curl to measure time-to-first-byte and total download
curl -o /dev/null -s -w "TTFB: %{time_starttransfer}s | Total: %{time_total}s\n" \
  http://localhost:8000/
# Expected: Total < 3s (the built SPA with Tailwind purge is typically < 200KB)
```

---

## Analyze Results

| Metric | Target | Action if missed |
|---|---|---|
| Single-user P95 | < 30s | Check LLM latency (`docker compose logs api`) |
| Concurrent error rate | < 10% | Increase `QUERY_OVERALL_TIMEOUT_SEC`, or scale workers |
| Admin endpoint | < 500ms | Check DB query indexes (PostgreSQL EXPLAIN) |
| SPA load | < 3s | Check `frontend/dist/` bundle size (`du -sh frontend/dist/`) |

---

## Performance Optimization Notes

- **LLM latency** is the dominant factor in query response time. `TRUEFOUNDRY_BASE_URL` endpoint latency directly impacts P95.
- **Vite build** with Tailwind purge typically produces < 200KB gzipped — no optimization needed for PoC.
- **Single Uvicorn worker**: Suitable for PoC (< 10 concurrent users). For production, set `--workers 4` or deploy with Gunicorn.
