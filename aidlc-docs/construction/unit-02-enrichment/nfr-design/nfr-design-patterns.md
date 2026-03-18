# NFR Design Patterns — UNIT-02: Enrichment Pipeline

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Design

---

## DP-ENC-01: LLM Retry Built Into LLMService (Q1=A)

**Requirement**: NFR-ENC-REL-01 — 2 retries, exponential backoff 2s/4s on transient LLM failures.
**Decision**: Retry logic lives inside `LLMService.complete()` and `LLMService.get_embedding()`. All callers receive retry transparently.

```python
# llm/llm_service.py

from tenacity import (
    retry, stop_after_attempt, wait_exponential,
    retry_if_exception_type
)
from openai import APIStatusError, APITimeoutError, APIConnectionError

class LLMService:
    def __init__(self):
        self.client = OpenAI(
            base_url=os.environ["TRUEFOUNDRY_BASE_URL"],
            api_key=os.environ["TRUEFOUNDRY_API_KEY"],
            timeout=15.0,  # NFR-ENC-PERF-01
        )
        self.model = os.environ.get("TRUEFOUNDRY_MODEL", "claude-sonnet-4-6")
        self.embedding_model = os.environ["TRUEFOUNDRY_EMBEDDING_MODEL"]

    @retry(
        stop=stop_after_attempt(3),           # 1 attempt + 2 retries
        wait=wait_exponential(multiplier=2, min=2, max=4),
        retry=retry_if_exception_type((APIStatusError, APITimeoutError, APIConnectionError)),
        reraise=True,
    )
    def complete(self, prompt: str, max_tokens: int = 500, temperature: float = 0.0) -> str:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=4),
        retry=retry_if_exception_type((APIStatusError, APITimeoutError, APIConnectionError)),
        reraise=True,
    )
    def get_embedding(self, text: str) -> list[float]:
        response = self.client.embeddings.create(
            model=self.embedding_model,
            input=text,
        )
        return response.data[0].embedding
```

**On retry exhaustion**: `reraise=True` propagates the original exception to the caller. The per-step `try/except` in `_enrich_single_signal()` catches it, logs WARNING, and records the failed step.

---

## DP-ENC-02: DB Write Retry Per Step (NFR-ENC-REL-02)

**Requirement**: NFR-ENC-REL-02 — 2 retries, 1s fixed wait on transient DB write errors.
**Decision**: A shared `_write_with_retry()` helper is used by each enrichment step writer.

```python
# enrichment/db_utils.py

from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type
from sqlalchemy.exc import OperationalError, DisconnectionError, IntegrityError
from sqlalchemy.orm import Session

@retry(
    stop=stop_after_attempt(3),    # 1 attempt + 2 retries
    wait=wait_fixed(1),
    retry=retry_if_exception_type((OperationalError, DisconnectionError)),
    reraise=True,
)
def write_with_retry(session: Session, record) -> None:
    """Merge and commit a single enrichment result record."""
    session.merge(record)
    session.flush()     # flush within the signal's shared transaction
```

`IntegrityError` is intentionally excluded from retry — logged at ERROR, treated as the step failing.
`session.flush()` (not `commit()`) is used because steps share one session per signal (DP-ENC-03).
The single `session.commit()` happens after all steps complete (in `EnrichmentService`).

---

## DP-ENC-03: Single Session Per Signal (Q2=A)

**Requirement**: BR-ENC-007 — each step result written immediately. NFR-ENC-REL-02 — DB write retry.
**Decision**: One SQLAlchemy session opened at the start of `_enrich_single_signal()`, passed to all 5 step writers and final status writes, committed once at the end.

```python
# enrichment/enrichment_service.py

def _enrich_single_signal(self, signal: RawSignal, run_id: UUID) -> None:
    with get_session() as session:
        completed_steps, failed_steps = [], []

        # Each step calls write_with_retry(session, record) then flushes
        # ... (5 steps with try/except each)

        # Final writes
        overall_status = (
            "COMPLETE" if not failed_steps
            else ("PARTIAL" if completed_steps else "FAILED")
        )
        write_with_retry(session, EnrichmentStatus(
            signal_id=signal.id,
            overall_status=overall_status,
            completed_steps=completed_steps,
            failed_steps=failed_steps,
            enriched_at=datetime.utcnow(),
        ))
        signal.is_enriched = True
        session.merge(signal)
        session.commit()   # single commit for all writes in this signal
```

**Session failure mid-signal**: If the session dies after step 3 flushes, the DB write retry (DP-ENC-02) handles reconnection. If the session cannot be recovered after retries, the per-step exception is caught, remaining steps are skipped, and `is_enriched` remains `False` (signal stays in the queue for the next run).

---

## DP-ENC-04: Component Singleton Pattern (Q3=A)

**Requirement**: Prompt files loaded once at startup (TSD-ENC-04). Components reused across all signals.
**Decision**: All 5 enrichment components + `LLMService` are instantiated once in `EnrichmentService.__init__()`.

```python
# enrichment/enrichment_service.py

class EnrichmentService:
    def __init__(self, engine):
        self.engine = engine
        self.llm = LLMService()                  # LLM client + retry wrapper
        self.classifier   = SignalClassifier(self.llm)
        self.product_mapper = ProductMapper(self.llm)
        self.theme_clusterer = ThemeClusterer(self.llm, engine)
        self.persona_extractor = PersonaExtractor(self.llm)
        self.sentiment_analyzer = SentimentAnalyzer(self.llm)
        self.alert = AlertWebhookService()
        self.logger = get_logger(__name__)
```

Prompts are loaded in each component's `__init__()` via `load_prompts()`. Restart required to reload prompts.

---

## DP-ENC-05: Per-Step Exception Isolation

**Requirement**: BR-ENC-008 — step failure logs WARNING, pipeline continues. Q5=B (partial enrichment).
**Decision**: Every enrichment step is wrapped in independent `try/except Exception`. Failures never propagate.

```python
# Pseudocode — repeated 5 times with different components/records

# Step N: <step name>
try:
    result = self.<component>.<method>(signal.raw_text)
    write_with_retry(session, <ResultRecord>(signal_id=signal.id, ...))
    completed_steps.append("<step_name>")
    logger.debug("Signal %s step <step_name> complete: %s", signal.id, result)
except Exception as exc:
    logger.warning(
        "Signal %s step <step_name> failed: %s",
        signal.id, sanitize_error(exc)    # no stack trace, no raw_text
    )
    failed_steps.append({"step": "<step_name>", "error": sanitize_error(exc)})
```

`sanitize_error()` extracts exception type and a short message — no stack traces, no API keys, no `raw_text` content (BR-ENC-010, SECURITY-15).

---

## DP-ENC-06: Sensitive Data Redaction (Reuse from UNIT-01)

**Requirement**: BR-ENC-025, SECURITY-03 — `SensitiveDataFilter` must be applied.
**Decision**: Import and reuse `SensitiveDataFilter` and `get_logger()` from `ingestion.logging_config`. No new filter implementation.

```python
from ingestion.logging_config import get_logger
logger = get_logger(__name__)  # SensitiveDataFilter already attached
```

---

## DP-ENC-07: Webhook Alert on FAILED Enrichment Run

**Requirement**: NFR-ENC-ALERT-01 — alert only on `EnrichmentRun.status=FAILED`.
**Decision**: Reuse `AlertWebhookService` from UNIT-01; call `notify_stale()` in `finalize_enrichment_run()`.

```python
# enrichment/enrichment_service.py

def finalize_enrichment_run(self, run_id: UUID, session: Session) -> None:
    # ... compute statuses, update run record ...
    if run.status == "FAILED":
        self.alert.notify_stale(
            source_name="enrichment",
            run_id=str(run_id),
        )
    logger.info("EnrichmentRun %s complete: %s", run_id, statuses)
```
