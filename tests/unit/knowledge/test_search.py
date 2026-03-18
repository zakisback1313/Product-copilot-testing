"""
Tests for HybridSearchEngine (knowledge/search.py).
"""

import uuid
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from knowledge.search import HybridSearchEngine, SearchFilters, SearchResult
from knowledge.utils import NoResultsFoundError


def _make_result(record_id: uuid.UUID | None = None, source_name: str = "JIRA") -> SearchResult:
    return SearchResult(
        record_id=record_id or uuid.uuid4(),
        record_type="SIGNAL",
        source_name=source_name,
        raw_text="some text",
    )


# ---------------------------------------------------------------------------
# fuse_results — RRF k=60 (BR-KNW-007)
# ---------------------------------------------------------------------------

def test_fuse_results_item_in_both_lists_scores_higher(mock_milvus, mock_llm, db_engine):
    """Item appearing in both semantic and keyword results gets higher RRF score."""
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)
    shared_id = uuid.uuid4()
    only_semantic_id = uuid.uuid4()

    semantic = [_make_result(shared_id), _make_result(only_semantic_id)]
    keyword = [_make_result(shared_id)]

    fused = engine.fuse_results(semantic, keyword)
    scores = {r.record_id: r.rrf_score for r in fused}

    assert scores[shared_id] > scores[only_semantic_id]


def test_fuse_results_deduplicates_on_record_id(mock_milvus, mock_llm, db_engine):
    """fuse_results() deduplicates — same record_id appears only once in output."""
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)
    shared_id = uuid.uuid4()

    result = _make_result(shared_id)
    fused = engine.fuse_results([result], [result])

    ids = [r.record_id for r in fused]
    assert ids.count(shared_id) == 1


def test_fuse_results_sorted_descending(mock_milvus, mock_llm, db_engine):
    """fuse_results() sorts results by rrf_score descending."""
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)
    shared_id = uuid.uuid4()
    other_id = uuid.uuid4()

    semantic = [_make_result(shared_id), _make_result(other_id)]
    keyword = [_make_result(shared_id)]

    fused = engine.fuse_results(semantic, keyword)
    scores = [r.rrf_score for r in fused]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# keyword_search — ILIKE (BR-KNW-006, BR-KNW-008)
# ---------------------------------------------------------------------------

def test_keyword_search_returns_matching_signals(
    mock_milvus, mock_llm, db_engine, db_session, sample_signal
):
    """keyword_search() returns signals whose raw_text matches the ILIKE pattern."""
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)
    # sample_signal has raw_text="test signal for knowledge indexing"
    results = engine.keyword_search("knowledge indexing", SearchFilters(), top_k=10)
    ids = [r.record_id for r in results]
    assert sample_signal.id in ids


# ---------------------------------------------------------------------------
# search — NoResultsFoundError (BR-KNW-016)
# ---------------------------------------------------------------------------

def test_search_raises_no_results_found_error(mock_milvus, mock_llm, db_engine):
    """search() raises NoResultsFoundError when both arms return empty (BR-KNW-016)."""
    mock_milvus.search.return_value = []
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)

    with pytest.raises(NoResultsFoundError):
        engine.search("xyzzy_no_match_12345", SearchFilters(), top_k=5)


# ---------------------------------------------------------------------------
# search — DEBUG timing (DP-KNW-06)
# ---------------------------------------------------------------------------

def test_search_logs_debug_timing(mock_milvus, mock_llm, db_engine, caplog):
    """search() emits a DEBUG timing log (DP-KNW-06)."""
    import logging
    mock_milvus.search.return_value = [
        {
            "record_id": str(uuid.uuid4()),
            "record_type": "SIGNAL",
            "source_name": "JIRA",
            "raw_text": "timing test",
            "semantic_score": 0.9,
            "metadata": {},
        }
    ]
    engine = HybridSearchEngine(llm=mock_llm, milvus=mock_milvus, engine=db_engine)

    with caplog.at_level(logging.DEBUG, logger="knowledge.search"):
        try:
            engine.search("timing test", SearchFilters(), top_k=5)
        except NoResultsFoundError:
            pass  # semantic returned hit, keyword may be empty — acceptable

    assert any("timing" in r.message for r in caplog.records)
