"""Unit tests for SentimentAnalyzer (LC-ENC-06, STR-010)."""

import pytest

from enrichment.analyzers.sentiment_analyzer import SentimentAnalyzer


@pytest.fixture
def analyzer(mock_llm, tmp_path, monkeypatch):
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "sentiment.txt").write_text(
        "Analyze: {text}", encoding="utf-8"
    )
    monkeypatch.setattr(
        "enrichment.analyzers.sentiment_analyzer._PROMPTS_DIR", prompts_dir
    )
    return SentimentAnalyzer(mock_llm)


def test_analyze_returns_positive(analyzer, mock_llm):
    mock_llm.complete.return_value = '{"label": "POSITIVE", "score": 0.8}'
    result = analyzer.analyze("Great product!")
    assert result.sentiment_label == "POSITIVE"
    assert result.sentiment_score == pytest.approx(0.8)


def test_analyze_returns_negative(analyzer, mock_llm):
    mock_llm.complete.return_value = '{"label": "NEGATIVE", "score": -0.9}'
    result = analyzer.analyze("This is terrible")
    assert result.sentiment_label == "NEGATIVE"
    assert result.sentiment_score == pytest.approx(-0.9)


def test_analyze_clamps_score_above_1(analyzer, mock_llm):
    """BR-ENC-021: score clamped to 1.0 if LLM returns > 1.0"""
    mock_llm.complete.return_value = '{"label": "POSITIVE", "score": 1.5}'
    result = analyzer.analyze("Extremely positive")
    assert result.sentiment_score == pytest.approx(1.0)


def test_analyze_clamps_score_below_minus_1(analyzer, mock_llm):
    """BR-ENC-021: score clamped to -1.0 if LLM returns < -1.0"""
    mock_llm.complete.return_value = '{"label": "NEGATIVE", "score": -2.0}'
    result = analyzer.analyze("Very negative")
    assert result.sentiment_score == pytest.approx(-1.0)


def test_analyze_defaults_on_parse_failure(analyzer, mock_llm):
    """BR-ENC-021: parse failure → NEUTRAL / 0.0"""
    mock_llm.complete.return_value = "not valid json"
    result = analyzer.analyze("some text")
    assert result.sentiment_label == "NEUTRAL"
    assert result.sentiment_score == pytest.approx(0.0)


def test_analyze_defaults_on_invalid_label(analyzer, mock_llm):
    """Invalid label → NEUTRAL"""
    mock_llm.complete.return_value = '{"label": "UNKNOWN", "score": 0.5}'
    result = analyzer.analyze("some text")
    assert result.sentiment_label == "NEUTRAL"
