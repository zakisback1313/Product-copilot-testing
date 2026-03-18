"""Unit tests for PersonaExtractor (LC-ENC-05, STR-009)."""

import pytest

from enrichment.extractors.persona_extractor import PersonaExtractor


@pytest.fixture
def extractor(mock_llm, tmp_path, monkeypatch):
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "extract_personas.txt").write_text(
        "Extract from: {text}", encoding="utf-8"
    )
    monkeypatch.setattr(
        "enrichment.extractors.persona_extractor._PROMPTS_DIR", prompts_dir
    )
    return PersonaExtractor(mock_llm)


def test_extract_returns_personas_and_topics(extractor, mock_llm):
    mock_llm.complete.return_value = (
        '{"personas": ["Clinical Nurse", "Admin"], "topics": ["login", "reporting"]}'
    )
    result = extractor.extract("Nurse needs login help")
    assert result.personas == ["Clinical Nurse", "Admin"]
    assert result.topics == ["login", "reporting"]


def test_extract_returns_empty_lists_when_none(extractor, mock_llm):
    """BR-ENC-019: empty list is a valid successful result."""
    mock_llm.complete.return_value = '{"personas": [], "topics": []}'
    result = extractor.extract("Some generic feedback")
    assert result.personas == []
    assert result.topics == []


def test_extract_stores_personas_as_is(extractor, mock_llm):
    """BR-ENC-020: personas stored without normalization."""
    mock_llm.complete.return_value = (
        '{"personas": ["Sr. Clinical Nurse Specialist"], "topics": []}'
    )
    result = extractor.extract("feedback text")
    assert result.personas == ["Sr. Clinical Nurse Specialist"]


def test_extract_handles_malformed_json(extractor, mock_llm):
    """Malformed JSON → returns empty lists (no exception raised)."""
    mock_llm.complete.return_value = "not json at all"
    result = extractor.extract("some signal")
    assert result.personas == []
    assert result.topics == []


def test_extract_handles_missing_keys(extractor, mock_llm):
    """JSON missing expected keys → returns empty lists."""
    mock_llm.complete.return_value = '{"unexpected_key": "value"}'
    result = extractor.extract("some signal")
    assert result.personas == []
