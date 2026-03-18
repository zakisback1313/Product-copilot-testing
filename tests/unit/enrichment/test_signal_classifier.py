"""Unit tests for SignalClassifier (LC-ENC-02, STR-006, STR-015)."""

import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from enrichment.classifiers.signal_classifier import SignalClassifier


@pytest.fixture
def classifier(mock_llm, tmp_path, monkeypatch):
    """Classifier with a temp prompts directory."""
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "classify.txt").write_text(
        "Classify: {text}", encoding="utf-8"
    )
    monkeypatch.setattr(
        "enrichment.classifiers.signal_classifier._PROMPTS_DIR", prompts_dir
    )
    return SignalClassifier(mock_llm)


def test_classify_returns_bug(classifier, mock_llm):
    mock_llm.complete.return_value = '{"label": "BUG", "confidence": 0.95}'
    result = classifier.classify("Login crashes on submit")
    assert result.signal_type == "BUG"
    assert result.confidence_score == pytest.approx(0.95)


def test_classify_returns_enhancement(classifier, mock_llm):
    mock_llm.complete.return_value = '{"label": "ENHANCEMENT", "confidence": 0.8}'
    result = classifier.classify("Please add dark mode")
    assert result.signal_type == "ENHANCEMENT"


def test_classify_invalid_label_defaults_to_other(classifier, mock_llm):
    """BR-ENC-011: invalid LLM label → OTHER, confidence=0.0"""
    mock_llm.complete.return_value = "UNKNOWN_LABEL confidence: 0.5"
    result = classifier.classify("Some signal")
    assert result.signal_type == "OTHER"
    assert result.confidence_score == 0.0


def test_classify_truncates_raw_response(classifier, mock_llm):
    long_response = "BUG " + "x" * 600
    mock_llm.complete.return_value = long_response
    result = classifier.classify("Some signal")
    assert len(result.raw_llm_response) <= 500


def test_override_sets_human_override_flag(classifier, db_session, sample_signal):
    """BR-ENC-012: override sets confidence_score=1.0, is_human_override=True"""
    classifier.override(sample_signal.id, "ENHANCEMENT", db_session)

    from enrichment.models import SignalClassification
    record = db_session.get(SignalClassification, sample_signal.id)
    assert record is not None
    assert record.is_human_override is True
    assert record.confidence_score == 1.0
    assert record.signal_type.value == "ENHANCEMENT"


def test_override_raises_on_invalid_label(classifier, db_session, sample_signal):
    with pytest.raises(ValueError, match="Invalid override label"):
        classifier.override(sample_signal.id, "INVALID", db_session)


def test_missing_prompt_file_raises(mock_llm, tmp_path, monkeypatch):
    empty_dir = tmp_path / "empty_prompts"
    empty_dir.mkdir()
    monkeypatch.setattr(
        "enrichment.classifiers.signal_classifier._PROMPTS_DIR", empty_dir
    )
    from enrichment.classifiers.signal_classifier import ConfigurationError
    with pytest.raises(ConfigurationError, match="Missing prompt file"):
        SignalClassifier(mock_llm)
