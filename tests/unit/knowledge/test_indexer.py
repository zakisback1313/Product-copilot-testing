"""
Tests for MilvusIndexer (knowledge/indexer.py).

All pymilvus Collection calls are mocked — no real Milvus required.
"""

import pytest
from unittest.mock import MagicMock, call, patch
from pymilvus.exceptions import MilvusException

from knowledge.indexer import MilvusIndexer, _build_milvus_expr


# ---------------------------------------------------------------------------
# _build_milvus_expr helper
# ---------------------------------------------------------------------------

def test_build_milvus_expr_empty():
    assert _build_milvus_expr({}) == ""


def test_build_milvus_expr_source_name():
    expr = _build_milvus_expr({"source_name": "JIRA"})
    assert 'source_name == "JIRA"' in expr


def test_build_milvus_expr_multiple_filters():
    expr = _build_milvus_expr({"source_name": "JIRA", "signal_type": "BUG"})
    assert "source_name" in expr
    assert "signal_type" in expr
    assert "&&" in expr


# ---------------------------------------------------------------------------
# MilvusIndexer.index_signal
# ---------------------------------------------------------------------------

@patch("knowledge.indexer.Collection")
@patch("knowledge.indexer.utility")
def test_index_signal_calls_insert(mock_utility, mock_collection_cls):
    """index_signal() calls collection.insert() with correct structure."""
    mock_utility.has_collection.return_value = True
    mock_col = MagicMock()
    mock_col.insert.return_value = MagicMock(primary_keys=[42])
    mock_collection_cls.return_value = mock_col

    indexer = MilvusIndexer()
    record = {
        "signal_id": "abc-123",
        "embedding": [0.1] * 1536,
        "source_name": "JIRA",
        "signal_type": "BUG",
        "product_area": "Platform",
        "theme_cluster_id": "",
        "sentiment_label": "NEGATIVE",
        "sentiment_score": 0.8,
        "personas": "[]",
        "topics": "[]",
        "indexed_at": 1700000000000,
    }
    pk = indexer.index_signal(record)
    assert pk == 42
    mock_col.insert.assert_called_once()


@patch("knowledge.indexer.Collection")
@patch("knowledge.indexer.utility")
def test_index_signal_retries_on_milvus_exception(mock_utility, mock_collection_cls):
    """index_signal() retries on MilvusException, succeeds on second attempt."""
    mock_utility.has_collection.return_value = True
    mock_col = MagicMock()
    mock_col.insert.side_effect = [
        MilvusException(message="connection lost"),
        MagicMock(primary_keys=[99]),
    ]
    mock_collection_cls.return_value = mock_col

    indexer = MilvusIndexer()
    record = {"signal_id": "retry-test", "embedding": [0.0] * 1536, "indexed_at": 0,
              "source_name": "", "signal_type": "", "product_area": "",
              "theme_cluster_id": "", "sentiment_label": "", "sentiment_score": 0.0,
              "personas": "[]", "topics": "[]"}
    pk = indexer.index_signal(record)
    assert pk == 99
    assert mock_col.insert.call_count == 2


@patch("knowledge.indexer.Collection")
@patch("knowledge.indexer.utility")
def test_index_signal_raises_after_max_retries(mock_utility, mock_collection_cls):
    """index_signal() raises MilvusException after 3 failed attempts (reraise=True)."""
    mock_utility.has_collection.return_value = True
    mock_col = MagicMock()
    mock_col.insert.side_effect = MilvusException(message="persistent failure")
    mock_collection_cls.return_value = mock_col

    indexer = MilvusIndexer()
    record = {"signal_id": "fail-test", "embedding": [0.0] * 1536, "indexed_at": 0,
              "source_name": "", "signal_type": "", "product_area": "",
              "theme_cluster_id": "", "sentiment_label": "", "sentiment_score": 0.0,
              "personas": "[]", "topics": "[]"}
    with pytest.raises(MilvusException):
        indexer.index_signal(record)
    assert mock_col.insert.call_count == 3


# ---------------------------------------------------------------------------
# MilvusIndexer.search
# ---------------------------------------------------------------------------

@patch("knowledge.indexer.Collection")
@patch("knowledge.indexer.utility")
def test_search_passes_filter_expr(mock_utility, mock_collection_cls):
    """search() passes filter expr to collection.search()."""
    mock_utility.has_collection.return_value = True
    mock_col = MagicMock()
    mock_col.search.return_value = [[]]  # empty hits for both collections
    mock_collection_cls.return_value = mock_col

    indexer = MilvusIndexer()
    results = indexer.search(
        query_embedding=[0.1] * 1536,
        filters={"source_name": "JIRA"},
        top_k=5,
    )
    # search called twice: signals + documents
    assert mock_col.search.call_count == 2
    call_kwargs = mock_col.search.call_args_list[0][1]
    assert call_kwargs.get("expr") == 'source_name == "JIRA"'


# ---------------------------------------------------------------------------
# MilvusIndexer.get_collection_stats
# ---------------------------------------------------------------------------

@patch("knowledge.indexer.Collection")
@patch("knowledge.indexer.utility")
def test_get_collection_stats_returns_counts(mock_utility, mock_collection_cls):
    """get_collection_stats() returns counts for both collections."""
    mock_utility.has_collection.return_value = True
    mock_col = MagicMock()
    mock_col.num_entities = 10
    mock_collection_cls.return_value = mock_col

    indexer = MilvusIndexer()
    stats = indexer.get_collection_stats()
    assert "signals_index" in stats
    assert "documents_index" in stats
    assert stats["signals_index"] == 10
