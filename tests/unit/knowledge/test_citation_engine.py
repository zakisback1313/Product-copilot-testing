"""
Tests for CitationEngine (knowledge/citation_engine.py).
"""

import uuid
from datetime import datetime
from unittest.mock import patch

import pytest

from ingestion.models import RawSignal, SourceType
from knowledge.citation_engine import CitationEngine
from knowledge.utils import CitationValidationError


def _make_result(record_id: uuid.UUID, source_name: str = "JIRA") -> dict:
    return {"record_id": str(record_id), "source_name": source_name}


# ---------------------------------------------------------------------------
# build_citations — marker assignment (BR-KNW-009)
# ---------------------------------------------------------------------------

def test_build_citations_assigns_numeric_markers(db_engine, db_session):
    """build_citations() assigns [1], [2], [3] markers to 3 results (BR-KNW-009)."""
    signals = []
    for _ in range(3):
        sig = RawSignal(
            id=uuid.uuid4(),
            source_id=f"SIG-{uuid.uuid4().hex[:8]}",
            source_type=SourceType.JIRA_JSD,
            raw_text="test",
            is_enriched=False,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
            ingested_at=datetime.utcnow(),
        )
        db_session.add(sig)
        signals.append(sig)
    db_session.flush()

    engine = CitationEngine(db_engine)
    results = [_make_result(s.id) for s in signals]
    bundle = engine.build_citations(results)

    markers = [c.marker for c in bundle.citations]
    assert markers == ["[1]", "[2]", "[3]"]


# ---------------------------------------------------------------------------
# format_sources_section (BR-KNW-010)
# ---------------------------------------------------------------------------

def test_format_sources_section_format(db_engine, db_session):
    """format_sources_section returns '[1] JIRA | {uuid}' format (BR-KNW-010)."""
    sig = RawSignal(
        id=uuid.uuid4(),
        source_id="SIG-FORMAT-001",
        source_type=SourceType.JIRA_JSD,
        raw_text="test",
        is_enriched=False,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        ingested_at=datetime.utcnow(),
    )
    db_session.add(sig)
    db_session.flush()

    engine = CitationEngine(db_engine)
    bundle = engine.build_citations([_make_result(sig.id, source_name="JIRA")])

    assert bundle.sources_section.startswith("**Sources**")
    assert f"[1] JIRA | {sig.id}" in bundle.sources_section


# ---------------------------------------------------------------------------
# validate_citations — missing record raises error (BR-KNW-011)
# ---------------------------------------------------------------------------

def test_validate_citations_raises_for_missing_record(db_engine):
    """validate_citations() raises CitationValidationError for unknown record_id (BR-KNW-011)."""
    engine = CitationEngine(db_engine)
    missing_id = uuid.uuid4()
    with pytest.raises(CitationValidationError) as exc_info:
        engine.validate_citations([missing_id])
    assert str(missing_id) in str(exc_info.value)


def test_validate_citations_passes_for_existing_signal(db_engine, db_session):
    """validate_citations() passes silently when all record IDs exist."""
    sig = RawSignal(
        id=uuid.uuid4(),
        source_id="SIG-VALID-001",
        source_type=SourceType.JIRA_JSD,
        raw_text="valid signal",
        is_enriched=False,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        ingested_at=datetime.utcnow(),
    )
    db_session.add(sig)
    db_session.flush()

    engine = CitationEngine(db_engine)
    # Should not raise
    engine.validate_citations([sig.id])
