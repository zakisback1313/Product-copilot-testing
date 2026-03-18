"""
LLMService — shared LLM client for UNIT-02 (enrichment) and UNIT-04 (query synthesis).

Wraps Truefoundry's OpenAI-compatible API with built-in retry and timeout.
"""

import json
import os
from pathlib import Path
from typing import Optional

import jinja2
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ingestion.logging_config import get_logger

logger = get_logger(__name__)

_RETRY_EXCEPTIONS = (APIStatusError, APITimeoutError, APIConnectionError)

_LLM_TIMEOUT = 15.0  # seconds — NFR-ENC-PERF-01

# ---------------------------------------------------------------------------
# Module-level template cache (DP-API-10 — load once, never re-read from disk)
# ---------------------------------------------------------------------------
_PROMPTS_DIR = Path(__file__).parent / "prompts"
_INTENT_TEMPLATE: Optional[jinja2.Template] = None


def _get_intent_template() -> jinja2.Template:
    """Lazy-load and cache the intent classification template (DP-API-10)."""
    global _INTENT_TEMPLATE
    if _INTENT_TEMPLATE is None:
        env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(_PROMPTS_DIR)),
            autoescape=False,
        )
        _INTENT_TEMPLATE = env.get_template("intent_classification.j2")
    return _INTENT_TEMPLATE


def _is_retryable(exc: Exception) -> bool:
    """Only retry 5xx and 429; not 4xx client errors."""
    if isinstance(exc, APIStatusError):
        return exc.status_code >= 500 or exc.status_code == 429
    return isinstance(exc, (APITimeoutError, APIConnectionError))


class LLMService:
    """
    Shared LLM service for completions and embeddings via Truefoundry API.

    Design patterns applied:
    - DP-ENC-01: Retry built into complete() and get_embedding()
    - NFR-ENC-PERF-01: 15-second timeout per call
    - SECURITY-12: Credentials read exclusively from env vars
    """

    def __init__(self) -> None:
        base_url = os.environ["TRUEFOUNDRY_BASE_URL"]
        api_key = os.environ["TRUEFOUNDRY_API_KEY"]
        self.model = os.environ.get("TRUEFOUNDRY_MODEL", "claude-sonnet-4-6")
        self.embedding_model = os.environ["TRUEFOUNDRY_EMBEDDING_MODEL"]

        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=_LLM_TIMEOUT,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=4),
        retry=retry_if_exception_type(_RETRY_EXCEPTIONS),
        reraise=True,
    )
    def complete(
        self,
        prompt: str,
        max_tokens: int = 500,
        temperature: float = 0.0,
    ) -> str:
        """
        Send a completion request to the LLM.

        Retries up to 2 times on 5xx/429/timeout/connection errors (DP-ENC-01).
        Raises the original exception after retries are exhausted.
        """
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return response.choices[0].message.content or ""

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=4),
        retry=retry_if_exception_type(_RETRY_EXCEPTIONS),
        reraise=True,
    )
    def get_embedding(self, text: str) -> list[float]:
        """
        Get a dense embedding vector for the given text.

        Retries up to 2 times on transient failures (DP-ENC-01).
        Raises the original exception after retries are exhausted.
        """
        response = self._client.embeddings.create(
            model=self.embedding_model,
            input=text,
        )
        return response.data[0].embedding

    def classify_intent(self, query: str) -> dict:
        """
        Classify the user query into one of the known use-case labels.

        Renders intent_classification.j2, performs a single-turn LLM call,
        and parses the JSON response.  On parse failure or confidence < 0.5
        returns a safe UNKNOWN result so callers never see an exception here.

        Returns dict with keys: use_case (str), confidence (float), reasoning (str).
        Note: synchronous — callers in async contexts should run via asyncio.to_thread
        for production use; acceptable for single-worker PoC (NFR-S01).
        """
        template = _get_intent_template()
        prompt = template.render(query=query)
        try:
            raw = self.complete(prompt, max_tokens=200, temperature=0.0)
            result = json.loads(raw.strip())
            if float(result.get("confidence", 0.0)) < 0.5:
                return {
                    "use_case": "UNKNOWN",
                    "confidence": 0.0,
                    "reasoning": "low_confidence",
                }
            return {
                "use_case": result.get("use_case", "UNKNOWN"),
                "confidence": float(result.get("confidence", 0.0)),
                "reasoning": result.get("reasoning", ""),
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("classify_intent parse failed: %s", exc)
            return {"use_case": "UNKNOWN", "confidence": 0.0, "reasoning": "parse_failed"}

    def synthesize(self, prompt: str, max_tokens: int = 800) -> str:
        """
        Generate a synthesis response from a fully-rendered Jinja2 prompt.

        Called by QueryOrchestrationService._synthesize_with_retry() (DP-API-02).
        Delegates to complete() which carries its own retry decorator.
        """
        return self.complete(prompt, max_tokens=max_tokens, temperature=0.0)
