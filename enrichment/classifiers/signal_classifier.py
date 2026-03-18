"""
SignalClassifier — classifies signals as BUG/ENHANCEMENT/SUPPORT/OTHER (COMP-07, STR-006).
Admin override support (STR-015, BR-ENC-012).
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from enrichment.models import SignalClassification, SignalType
from ingestion.logging_config import get_logger
from llm.llm_service import LLMService

logger = get_logger(__name__)

_VALID_LABELS = {t.value for t in SignalType}
_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


class ConfigurationError(Exception):
    pass


@dataclass
class ClassificationResult:
    signal_type: str
    confidence_score: float
    raw_llm_response: str


class SignalClassifier:
    """
    Classifies a RawSignal's raw_text into BUG / ENHANCEMENT / SUPPORT / OTHER.

    Rules applied:
    - BR-ENC-011: Invalid LLM label → OTHER, confidence_score=0.0
    - BR-ENC-012: Human override (confidence_score=1.0, is_human_override=True) cannot
      be overwritten by automated re-classification
    - TSD-ENC-04: Prompt loaded once at __init__; restart required to change
    """

    def __init__(self, llm: LLMService) -> None:
        self._llm = llm
        prompt_path = _PROMPTS_DIR / "classify.txt"
        if not prompt_path.exists():
            raise ConfigurationError(f"Missing prompt file: {prompt_path}")
        self._prompt_template = prompt_path.read_text(encoding="utf-8")

    def classify(self, raw_text: str) -> ClassificationResult:
        """
        Classify a signal. Returns ClassificationResult.
        On invalid LLM label, defaults to OTHER with confidence=0.0 (BR-ENC-011).
        """
        prompt = self._prompt_template.format(text=raw_text)
        response = self._llm.complete(prompt, max_tokens=100)

        label = self._parse_label(response)
        confidence = self._parse_confidence(response)

        if label not in _VALID_LABELS:
            logger.warning("Invalid LLM classification label %r — defaulting to OTHER", label)
            label = SignalType.OTHER.value
            confidence = 0.0

        return ClassificationResult(
            signal_type=label,
            confidence_score=confidence,
            raw_llm_response=response[:500],  # truncate per domain spec
        )

    def override(self, signal_id: uuid.UUID, new_label: str, session: Session) -> None:
        """
        Write a human-verified classification override (STR-015, BR-ENC-012).
        Sets confidence_score=1.0, is_human_override=True.
        Future automated re-classification must not overwrite this record.
        """
        if new_label not in _VALID_LABELS:
            raise ValueError(f"Invalid override label: {new_label!r}. Must be one of {_VALID_LABELS}")

        record = SignalClassification(
            signal_id=signal_id,
            signal_type=SignalType(new_label),
            confidence_score=1.0,
            raw_llm_response="[human override]",
            classified_at=datetime.utcnow(),
            is_human_override=True,
        )
        session.merge(record)
        session.commit()
        logger.info("Classification override applied for signal %s → %s", signal_id, new_label)

    @staticmethod
    def _parse_label(response: str) -> str:
        """Extract the first recognized classification label from the LLM response."""
        upper = response.upper()
        for label in _VALID_LABELS:
            if label in upper:
                return label
        return SignalType.OTHER.value

    @staticmethod
    def _parse_confidence(response: str) -> float:
        """Extract confidence score (0.0–1.0) from LLM response if present."""
        match = re.search(r"confidence[:\s]+([0-9]*\.?[0-9]+)", response, re.IGNORECASE)
        if match:
            try:
                score = float(match.group(1))
                return max(0.0, min(1.0, score))
            except ValueError:
                pass
        return 0.8  # default when not explicitly provided
