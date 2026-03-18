# Unit Test Execution Instructions — Innovaccer Product Copilot

**Generated**: 2026-03-18

---

## Backend Unit Tests (pytest)

### Prerequisites

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

No live services required — all external dependencies are mocked.

### Run all backend unit tests

```bash
pytest tests/unit/ -v
```

### Run tests by unit

```bash
# UNIT-01: Data Ingestion Service
pytest tests/unit/ingestion/ -v

# UNIT-02: Enrichment Pipeline
pytest tests/unit/enrichment/ -v

# UNIT-03: Knowledge Layer
pytest tests/unit/knowledge/ -v

# UNIT-04: Query API + LLM Integration
pytest tests/unit/api/ -v
```

### Run with coverage report

```bash
pytest tests/unit/ --cov=ingestion --cov=enrichment --cov=knowledge --cov=api --cov=llm \
  --cov-report=term-missing --cov-report=html:coverage-html/
```

Coverage report: `coverage-html/index.html`

### Expected test counts

| Unit | Test Files | Approx. Test Count |
|---|---|---|
| UNIT-01: Ingestion | 6 files | ~40 tests |
| UNIT-02: Enrichment | 7 files | ~45 tests |
| UNIT-03: Knowledge | 7 files | ~40 tests |
| UNIT-04: Query API | 5 files | ~35 tests |
| **Total backend** | **25 files** | **~160 tests** |

All tests: 0 failures, 0 errors expected.

---

## Frontend Unit Tests (Vitest)

### Prerequisites

```bash
cd frontend
npm install
```

### Run all frontend unit tests

```bash
cd frontend
npm test
```

### Run in watch mode (development)

```bash
cd frontend
npm run test:watch
```

### Expected test counts

| Test File | Tests |
|---|---|
| `ChatInput.test.jsx` | 6 tests |
| `MessageBubble.test.jsx` | 5 tests |
| `MetricsDashboard.test.jsx` | 7 tests (3 colour unit + 4 render) |
| `SourcesTable.test.jsx` | 5 tests |
| `api.test.js` | 5 tests |
| **Total frontend** | **28 tests** |

All tests: 0 failures expected.

---

## Review Test Results

### Backend: pytest output

```
tests/unit/ingestion/test_models.py::... PASSED
tests/unit/ingestion/test_retry.py::... PASSED
...
======================== 160 passed in X.Xs ========================
```

### Frontend: Vitest output

```
 ✓ src/__tests__/api.test.js (5 tests)
 ✓ src/__tests__/ChatInput.test.jsx (6 tests)
 ✓ src/__tests__/MessageBubble.test.jsx (5 tests)
 ✓ src/__tests__/MetricsDashboard.test.jsx (7 tests)
 ✓ src/__tests__/SourcesTable.test.jsx (5 tests)

 Test Files  5 passed (5)
 Tests       28 passed (28)
```

---

## Fix Failing Tests

1. Review pytest or Vitest output for the failing test name and assertion
2. Check `tests/unit/<unit>/conftest.py` for fixture definitions
3. Fix the source code or test expectation
4. Rerun the specific test file:
   ```bash
   # Backend:
   pytest tests/unit/api/test_query_service.py -v
   # Frontend:
   cd frontend && npx vitest run src/__tests__/ChatInput.test.jsx
   ```
