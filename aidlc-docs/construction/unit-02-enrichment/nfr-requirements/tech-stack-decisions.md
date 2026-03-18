# Tech Stack Decisions — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## TSD-ENC-01: LLM HTTP Client — `openai` SDK (already in requirements.txt)

**Decision**: Use the `openai` Python SDK (>=1.14.0, already added in UNIT-01) to call the Truefoundry API.
Truefoundry exposes an OpenAI-compatible `/v1/chat/completions` and `/v1/embeddings` interface.

**Rationale**: The `openai` SDK handles connection pooling, request serialization, and response parsing natively.
Built-in `timeout` parameter on `client.chat.completions.create()` and `client.embeddings.create()` satisfies NFR-ENC-PERF-01 (15s timeout).

**Configuration**:
```python
from openai import OpenAI
client = OpenAI(
    base_url=os.environ["TRUEFOUNDRY_BASE_URL"],
    api_key=os.environ["TRUEFOUNDRY_API_KEY"],
    timeout=15.0,  # NFR-ENC-PERF-01
)
```

**No new dependency** — already in `requirements.txt`.

---

## TSD-ENC-02: LLM Retry — `tenacity` (already in requirements.txt)

**Decision**: Use `tenacity` (>=8.2.0, already added in UNIT-01) for LLM call retry logic.

**Pattern** (NFR-ENC-REL-01 — 2 retries, exponential backoff 2s/4s):
```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from openai import APIStatusError, APITimeoutError, APIConnectionError

@retry(
    stop=stop_after_attempt(3),           # 1 attempt + 2 retries
    wait=wait_exponential(multiplier=2, min=2, max=4),
    retry=retry_if_exception_type((APIStatusError, APITimeoutError, APIConnectionError)),
    reraise=True,
)
def _call_llm_with_retry(client, **kwargs):
    return client.chat.completions.create(**kwargs)
```

**Note**: `APIStatusError` covers HTTP 5xx and 429; `APITimeoutError` covers the 15s timeout; `APIConnectionError` covers network drops.
`reraise=True` ensures exhausted retries propagate as the original exception, caught by the per-step `try/except` in `_enrich_single_signal()`.

**No new dependency** — already in `requirements.txt`.

---

## TSD-ENC-03: DB Write Retry — `tenacity` (already in requirements.txt)

**Decision**: Use `tenacity` for per-step DB write retry (NFR-ENC-REL-02 — 2 retries, 1s wait).

**Pattern**:
```python
from sqlalchemy.exc import OperationalError, DisconnectionError

@retry(
    stop=stop_after_attempt(3),
    wait=wait_fixed(1),
    retry=retry_if_exception_type((OperationalError, DisconnectionError)),
    reraise=True,
)
def _write_with_retry(session, record):
    session.merge(record)
    session.commit()
```

`IntegrityError` is intentionally excluded from retry — logged at ERROR, treated as step failure.

**No new dependency** — already in `requirements.txt`.

---

## TSD-ENC-04: Prompt File Loading — `pathlib` (stdlib)

**Decision**: Use Python's standard library `pathlib.Path` to load prompt templates at service startup.

**Pattern** (NFR-ENC-MAINT-01):
```python
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent / "prompts"

def load_prompts() -> dict[str, str]:
    required = ["classify.txt", "map_product.txt", "label_cluster.txt",
                "extract_personas.txt", "sentiment.txt"]
    prompts = {}
    for name in required:
        path = PROMPTS_DIR / name
        if not path.exists():
            raise ConfigurationError(f"Missing prompt file: {path}")
        prompts[name.replace(".txt", "")] = path.read_text(encoding="utf-8")
    return prompts
```

Prompts are stored as a module-level dict, loaded once at startup.

**No new dependency** — stdlib only.

---

## TSD-ENC-05: Logging — `logging` + `SensitiveDataFilter` (stdlib + UNIT-01 reuse)

**Decision**: Reuse `ingestion.logging_config.SensitiveDataFilter` and `get_logger()` for all enrichment components.

**Import pattern**:
```python
from ingestion.logging_config import get_logger
logger = get_logger(__name__)
```

`LOG_LEVEL` env var (existing) controls level.
No new dependency required — reuses UNIT-01 module.

---

## TSD-ENC-06: String Similarity for Product Mapping — `difflib` (stdlib)

**Decision**: Use `difflib.get_close_matches()` for fuzzy product area matching (BR-ENC-014 — closest match above 80% similarity).

**Pattern**:
```python
import difflib

def find_closest_product_area(llm_response: str, areas: list[str]) -> str:
    matches = difflib.get_close_matches(
        llm_response.strip().lower(),
        [a.lower() for a in areas],
        n=1,
        cutoff=0.8,   # BR-ENC-014: must exceed 80% similarity
    )
    if matches:
        # Return original-case area that matches
        lower_to_orig = {a.lower(): a for a in areas}
        return lower_to_orig[matches[0]]
    return "OTHER"
```

**No new dependency** — stdlib `difflib`.

---

## TSD-ENC-07: Webhook Alerting — `AlertWebhookService` (UNIT-01 reuse)

**Decision**: Reuse `ingestion.alert.AlertWebhookService` for enrichment run failure alerts (NFR-ENC-ALERT-01).

**Import pattern**:
```python
from ingestion.alert import AlertWebhookService
alert_service = AlertWebhookService()
# called in finalize_enrichment_run() when status=FAILED
alert_service.notify_stale(source_name="enrichment", run_id=str(run_id))
```

**No new dependency** — reuses UNIT-01 module.

---

## Environment Variable Reference — UNIT-02

| Variable | Required | Default | Description |
|---|---|---|---|
| `TRUEFOUNDRY_BASE_URL` | Yes | — | Truefoundry API base URL |
| `TRUEFOUNDRY_API_KEY` | Yes | — | Truefoundry API key (never logged) |
| `TRUEFOUNDRY_MODEL` | No | `claude-sonnet-4-6` | LLM model for completions |
| `TRUEFOUNDRY_EMBEDDING_MODEL` | No | — | Embedding model name |
| `PRODUCT_AREAS` | Yes | — | Comma-separated product area list (BR-ENC-013) |
| `THEME_CLUSTER_DISTANCE_THRESHOLD` | No | `0.3` | Cosine distance threshold for cluster assignment |
| `LOG_LEVEL` | No | `INFO` | Logging level (`DEBUG`/`INFO`/`WARNING`) |
| `ALERT_WEBHOOK_URL` | No | — | Webhook URL for FAILED run alerts |
| `DATABASE_URL` | Yes | — | PostgreSQL connection string (shared with UNIT-01) |

---

## No New Dependencies Required

All NFR patterns for UNIT-02 are satisfied by:
- Libraries already in `requirements.txt` (`openai`, `tenacity`, `sqlalchemy`)
- Python stdlib (`pathlib`, `difflib`, `logging`)
- UNIT-01 module reuse (`ingestion.logging_config`, `ingestion.alert`)

**`requirements.txt` additions from UNIT-02**: None.
