"""
Unit tests for use-case query handlers (api/query/handlers.py).

Tests:
  - Each handler's build_filters() returns correct source_types
  - LostDealAnalysisHandler.pre_check(): 0 Salesforce chunks → early response
  - LostDealAnalysisHandler.pre_check(): ≥ 1 Salesforce chunk → None (no early exit)
  - RoadmapGapDetectionHandler.post_process(): > 10 gaps → pagination note
  - RoadmapGapDetectionHandler.post_process(): ≤ 10 gaps → no pagination note
  - RoadmapSynthesisHandler.post_process(): unclassified_count > 0 → footnote
  - RoadmapSynthesisHandler.post_process(): unclassified_count = 0 → no footnote
"""
import pytest

from api.query.handlers import (
    ExecutiveInsightHandler,
    LostDealAnalysisHandler,
    RoadmapGapDetectionHandler,
    RoadmapSynthesisHandler,
)
from api.query.schemas import SearchChunk


def _make_chunk(source_type: str) -> SearchChunk:
    return SearchChunk(
        chunk_id="c1",
        source_id="s1",
        source_type=source_type,
        content="content",
        score=0.8,
    )


# ---------------------------------------------------------------------------
# build_filters()
# ---------------------------------------------------------------------------

def test_roadmap_synthesis_filters():
    h = RoadmapSynthesisHandler()
    f = h.build_filters()
    assert "JIRA_JSD" in f["source_types"]
    assert "KLAS" in f["source_types"]
    assert "SALESFORCE" not in f["source_types"]


def test_gap_detection_filters():
    h = RoadmapGapDetectionHandler()
    f = h.build_filters()
    for source in ["JIRA_JSD", "KLAS", "CONFLUENCE", "GOOGLE_DRIVE", "JIRA_IPD"]:
        assert source in f["source_types"]


def test_lost_deal_filters():
    h = LostDealAnalysisHandler()
    f = h.build_filters()
    assert "SALESFORCE" in f["source_types"]
    assert "KLAS" in f["source_types"]
    assert "JIRA_JSD" not in f["source_types"]


def test_executive_insight_filters():
    h = ExecutiveInsightHandler()
    f = h.build_filters()
    for source in ["JIRA_JSD", "KLAS", "SALESFORCE", "CONFLUENCE", "JIRA_IPD"]:
        assert source in f["source_types"]


# ---------------------------------------------------------------------------
# LostDealAnalysisHandler.pre_check()
# ---------------------------------------------------------------------------

def test_lost_deal_pre_check_no_salesforce_returns_early_response():
    h = LostDealAnalysisHandler()
    chunks = [_make_chunk("KLAS"), _make_chunk("KLAS")]
    result = h.pre_check(chunks)
    assert result is not None
    assert "no lost deal records" in result.lower()


def test_lost_deal_pre_check_with_salesforce_returns_none():
    h = LostDealAnalysisHandler()
    chunks = [_make_chunk("SALESFORCE"), _make_chunk("KLAS")]
    result = h.pre_check(chunks)
    assert result is None


def test_lost_deal_pre_check_empty_chunks_returns_early_response():
    h = LostDealAnalysisHandler()
    result = h.pre_check([])
    assert result is not None


# ---------------------------------------------------------------------------
# RoadmapGapDetectionHandler.post_process()
# ---------------------------------------------------------------------------

def test_gap_detection_post_process_more_than_10_gaps():
    h = RoadmapGapDetectionHandler()
    text = "Gap analysis results."
    result = h.post_process(text, [], gap_count=15)
    assert "Showing 10 of 15" in result


def test_gap_detection_post_process_exactly_10_gaps_no_note():
    h = RoadmapGapDetectionHandler()
    text = "Gap analysis results."
    result = h.post_process(text, [], gap_count=10)
    assert "Showing" not in result


def test_gap_detection_post_process_no_kwargs():
    h = RoadmapGapDetectionHandler()
    text = "Gap analysis results."
    result = h.post_process(text, [])
    assert result == text


# ---------------------------------------------------------------------------
# RoadmapSynthesisHandler.post_process()
# ---------------------------------------------------------------------------

def test_synthesis_post_process_with_unclassified():
    h = RoadmapSynthesisHandler()
    text = "Themes identified."
    result = h.post_process(text, [], unclassified_count=5)
    assert "5 signal(s)" in result
    assert "excluded" in result.lower()


def test_synthesis_post_process_no_unclassified():
    h = RoadmapSynthesisHandler()
    text = "Themes identified."
    result = h.post_process(text, [], unclassified_count=0)
    assert result == text


def test_synthesis_post_process_no_kwargs():
    h = RoadmapSynthesisHandler()
    text = "Themes identified."
    result = h.post_process(text, [])
    assert result == text
