"""
ProductMapper — maps signals to a product area from PRODUCT_AREAS env var (COMP-08, STR-007).
Uses difflib fuzzy matching to normalize LLM response to known product areas (BR-ENC-014).
"""

import difflib
import os
from dataclasses import dataclass
from pathlib import Path

from ingestion.logging_config import get_logger
from llm.llm_service import LLMService

logger = get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
_SIMILARITY_CUTOFF = 0.8  # BR-ENC-014: must exceed 80% similarity


class ConfigurationError(Exception):
    pass


@dataclass
class ProductMappingResult:
    product_area: str


class ProductMapper:
    """
    Maps a signal's raw_text to a product area from the PRODUCT_AREAS env list.

    Rules applied:
    - BR-ENC-013: PRODUCT_AREAS env var required; ConfigurationError at startup if missing
    - BR-ENC-014: LLM response fuzzy-matched to known areas; no match >80% → "OTHER"
    - TSD-ENC-04: Prompt and product list loaded once at init
    - TSD-ENC-06: difflib.get_close_matches for fuzzy matching
    """

    def __init__(self, llm: LLMService) -> None:
        self._llm = llm
        self._product_areas = self._load_product_areas()

        prompt_path = _PROMPTS_DIR / "map_product.txt"
        if not prompt_path.exists():
            raise ConfigurationError(f"Missing prompt file: {prompt_path}")
        self._prompt_template = prompt_path.read_text(encoding="utf-8")

    def map(self, raw_text: str) -> ProductMappingResult:
        """
        Map a signal to a product area.
        Returns "OTHER" if LLM response doesn't match any known area above 80% (BR-ENC-014).
        """
        areas_str = ", ".join(self._product_areas)
        prompt = self._prompt_template.format(text=raw_text, areas=areas_str)
        response = self._llm.complete(prompt, max_tokens=100)

        product_area = self._normalize_response(response.strip())
        logger.debug("Product mapping result: %r", product_area)
        return ProductMappingResult(product_area=product_area)

    def _normalize_response(self, raw_response: str) -> str:
        """
        Normalize LLM response to a known product area using fuzzy matching (BR-ENC-014).
        Case-insensitive; returns "OTHER" if no match exceeds 80% similarity.
        """
        lower_areas = [a.lower() for a in self._product_areas]
        lower_to_orig = {a.lower(): a for a in self._product_areas}

        # First try case-insensitive exact match
        if raw_response.lower() in lower_to_orig:
            return lower_to_orig[raw_response.lower()]

        # Fuzzy match
        matches = difflib.get_close_matches(
            raw_response.lower(), lower_areas, n=1, cutoff=_SIMILARITY_CUTOFF
        )
        if matches:
            return lower_to_orig[matches[0]]

        logger.warning(
            "No product area match for LLM response %r (areas: %s) — defaulting to OTHER",
            raw_response,
            ", ".join(self._product_areas),
        )
        return "OTHER"

    @staticmethod
    def _load_product_areas() -> list[str]:
        """Load product areas from PRODUCT_AREAS env var (BR-ENC-013)."""
        raw = os.environ.get("PRODUCT_AREAS", "")
        if not raw.strip():
            raise ConfigurationError(
                "PRODUCT_AREAS env var is required but missing or empty. "
                "Set a comma-separated list of product area names."
            )
        return [p.strip() for p in raw.split(",") if p.strip()]
