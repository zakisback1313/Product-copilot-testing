"""
SentimentAnalyzer — sentiment analysis for customer feedback signals (COMP-11, STR-010).
"""

import json
from dataclasses import dataclass
from pathlib import Path

from ingestion.logging_config import get_logger
from llm.llm_service import LLMService

logger = get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
_VALID_LABELS = {"POSITIVE", "NEGATIVE", "NEUTRAL", "MIXED"}


class ConfigurationError(Exception):
    pass


@dataclass
class SentimentResult:
    sentiment_label: str
    sentiment_score: float


class SentimentAnalyzer:
    """
    Analyzes sentiment of a signal's raw_text.

    Rules applied:
    - BR-ENC-021: sentiment_score clamped to [-1.0, 1.0]
    - BR-ENC-021: Parse failure → score=0.0, label=NEUTRAL
    - TSD-ENC-04: Prompt loaded once at init
    """

    def __init__(self, llm: LLMService) -> None:
        self._llm = llm
        prompt_path = _PROMPTS_DIR / "sentiment.txt"
        if not prompt_path.exists():
            raise ConfigurationError(f"Missing prompt file: {prompt_path}")
        self._prompt_template = prompt_path.read_text(encoding="utf-8")

    def analyze(self, raw_text: str) -> SentimentResult:
        """
        Analyze sentiment of raw_text.
        Returns NEUTRAL / score=0.0 on parse failure (BR-ENC-021).
        """
        prompt = self._prompt_template.format(text=raw_text)
        response = self._llm.complete(prompt, max_tokens=100)

        label, score = self._parse_response(response)
        logger.debug("Sentiment result: %s (%.3f)", label, score)
        return SentimentResult(sentiment_label=label, sentiment_score=score)

    @staticmethod
    def _parse_response(response: str) -> tuple[str, float]:
        """
        Parse JSON response from LLM.
        Expected format: {"label": "POSITIVE", "score": 0.8}
        Returns ("NEUTRAL", 0.0) on any parse error (BR-ENC-021).
        """
        try:
            start = response.find("{")
            end = response.rfind("}") + 1
            if start == -1 or end == 0:
                return "NEUTRAL", 0.0
            data = json.loads(response[start:end])

            label = str(data.get("label", "NEUTRAL")).upper().strip()
            if label not in _VALID_LABELS:
                label = "NEUTRAL"

            raw_score = data.get("score", 0.0)
            score = float(raw_score)
            # Clamp to [-1.0, 1.0] (BR-ENC-021)
            score = max(-1.0, min(1.0, score))

            return label, score

        except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
            logger.warning("Failed to parse sentiment JSON response — defaulting to NEUTRAL/0.0")
            return "NEUTRAL", 0.0
