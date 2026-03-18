"""
PersonaExtractor — extracts persona and topic mentions from signals (COMP-10, STR-009).
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from ingestion.logging_config import get_logger
from llm.llm_service import LLMService

logger = get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


class ConfigurationError(Exception):
    pass


@dataclass
class PersonaExtractionResult:
    personas: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)


class PersonaExtractor:
    """
    Extracts persona and topic mentions from signal raw_text.

    Rules applied:
    - BR-ENC-019: Empty personas list [] is a valid successful result
    - BR-ENC-020: Personas stored as-is — no normalization to fixed taxonomy
    - TSD-ENC-04: Prompt loaded once at init
    """

    def __init__(self, llm: LLMService) -> None:
        self._llm = llm
        prompt_path = _PROMPTS_DIR / "extract_personas.txt"
        if not prompt_path.exists():
            raise ConfigurationError(f"Missing prompt file: {prompt_path}")
        self._prompt_template = prompt_path.read_text(encoding="utf-8")

    def extract(self, raw_text: str) -> PersonaExtractionResult:
        """
        Extract personas and topics from raw_text.
        Returns empty lists on parse failure — treated as successful extraction (BR-ENC-019).
        """
        prompt = self._prompt_template.format(text=raw_text)
        response = self._llm.complete(prompt, max_tokens=200)

        personas, topics = self._parse_response(response)
        logger.debug("Persona extraction: %d personas, %d topics", len(personas), len(topics))
        return PersonaExtractionResult(personas=personas, topics=topics)

    @staticmethod
    def _parse_response(response: str) -> tuple[list[str], list[str]]:
        """
        Parse JSON response from LLM.
        Expected format: {"personas": [...], "topics": [...]}
        Returns ([], []) on any parse error.
        """
        try:
            # Extract JSON block from response
            start = response.find("{")
            end = response.rfind("}") + 1
            if start == -1 or end == 0:
                return [], []
            data = json.loads(response[start:end])
            personas = [str(p) for p in data.get("personas", []) if p]
            topics = [str(t) for t in data.get("topics", []) if t]
            return personas, topics
        except (json.JSONDecodeError, TypeError, AttributeError):
            logger.warning("Failed to parse persona extraction JSON response")
            return [], []
