"""Unit tests for ProductMapper (LC-ENC-03, STR-007)."""

import pytest

from enrichment.classifiers.product_mapper import ConfigurationError, ProductMapper


@pytest.fixture
def mapper(mock_llm, tmp_path, monkeypatch):
    monkeypatch.setenv("PRODUCT_AREAS", "Analytics,Interoperability,Care Management,Platform")
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "map_product.txt").write_text(
        "Map to area from {areas}: {text}", encoding="utf-8"
    )
    monkeypatch.setattr(
        "enrichment.classifiers.product_mapper._PROMPTS_DIR", prompts_dir
    )
    return ProductMapper(mock_llm)


def test_map_exact_match(mapper, mock_llm):
    mock_llm.complete.return_value = "Analytics"
    result = mapper.map("Show me the analytics dashboard")
    assert result.product_area == "Analytics"


def test_map_case_insensitive_match(mapper, mock_llm):
    mock_llm.complete.return_value = "analytics"
    result = mapper.map("analytics query")
    assert result.product_area == "Analytics"


def test_map_fuzzy_match_above_threshold(mapper, mock_llm):
    """BR-ENC-014: closest match above 80% similarity is used."""
    mock_llm.complete.return_value = "Analytic"  # close to "Analytics"
    result = mapper.map("some signal")
    assert result.product_area == "Analytics"


def test_map_no_match_returns_other(mapper, mock_llm):
    """BR-ENC-014: no match above 80% → OTHER"""
    mock_llm.complete.return_value = "Completely Unrelated XYZ"
    result = mapper.map("some signal")
    assert result.product_area == "OTHER"


def test_missing_product_areas_raises_config_error(mock_llm, monkeypatch, tmp_path):
    """BR-ENC-013: ConfigurationError if PRODUCT_AREAS missing"""
    monkeypatch.delenv("PRODUCT_AREAS", raising=False)
    monkeypatch.setenv("PRODUCT_AREAS", "")
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "map_product.txt").write_text("{text} {areas}", encoding="utf-8")
    monkeypatch.setattr(
        "enrichment.classifiers.product_mapper._PROMPTS_DIR", prompts_dir
    )
    with pytest.raises(ConfigurationError):
        ProductMapper(mock_llm)
