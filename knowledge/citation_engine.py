"""
CitationEngine — LC-KNW-03 (STR-013).

Converts ranked search results into numbered inline citation markers
and a formatted Sources section.

Business rules:
  BR-KNW-009: Numeric markers [1], [2], [3] ...
  BR-KNW-010: Sources section = "[n] source_name | record_id"
  BR-KNW-011: Raise CitationValidationError if any cited record_id
              does not exist in ingested_signals or ingested_documents
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from ingestion.logging_config import get_logger
from ingestion.models import RawDocument, RawSignal
from knowledge.utils import CitationValidationError

logger = get_logger(__name__)


@dataclass
class Citation:
    marker: str          # e.g. "[1]"
    source_name: str
    record_id: uuid.UUID
    is_valid: bool = True


@dataclass
class CitationBundle:
    citations: list[Citation]
    sources_section: str


class CitationEngine:
    """
    Build, validate, and format citations from search results.
    Caller (UNIT-04) is responsible for weaving inline markers into
    the LLM synthesis response text.
    """

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def build_citations(self, search_results: list[dict]) -> CitationBundle:
        """
        Assign [1][2][3] markers to search results, validate existence,
        and format the Sources section (BR-KNW-009/010/011).
        """
        citations: list[Citation] = []
        for i, result in enumerate(search_results, start=1):
            record_id = result.get("record_id") or result.get("id")
            if isinstance(record_id, str):
                record_id = uuid.UUID(record_id)
            citations.append(Citation(
                marker=f"[{i}]",
                source_name=result.get("source_name", ""),
                record_id=record_id,
            ))

        self.validate_citations([c.record_id for c in citations])
        sources_section = self.format_sources_section(citations)
        return CitationBundle(citations=citations, sources_section=sources_section)

    def validate_citations(self, record_ids: list[uuid.UUID]) -> None:
        """
        Raise CitationValidationError if any record_id is missing from the DB
        (BR-KNW-011). Checks both ingested_signals and ingested_documents.
        """
        if not record_ids:
            return

        with Session(self._engine) as session:
            for rid in record_ids:
                in_signals = session.get(RawSignal, rid) is not None
                in_docs = session.get(RawDocument, rid) is not None
                if not in_signals and not in_docs:
                    raise CitationValidationError(
                        f"Citation source {rid} not found in ingested_signals or ingested_documents"
                    )

    def format_sources_section(self, citations: list[Citation]) -> str:
        """
        Format markdown Sources section.
        Format: "[n] source_name | record_id" (BR-KNW-010).
        """
        lines = [
            f"{c.marker} {c.source_name} | {c.record_id}"
            for c in citations
        ]
        return "**Sources**\n" + "\n".join(lines)
