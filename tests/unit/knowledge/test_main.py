"""
Tests for knowledge/main.py — FastAPI HTTP endpoints.

All service singletons are replaced with MagicMock instances via
app state patching before each test.
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Patch Milvus connection before importing main to avoid side effects
with patch("pymilvus.connections.connect"), \
     patch("knowledge.indexer.utility"), \
     patch("knowledge.indexer.Collection"):
    from knowledge import main as knowledge_main
    from knowledge.main import app

from knowledge.citation_engine import CitationBundle, Citation
from knowledge.freshness_tracker import FreshnessStatus
from knowledge.indexing_service import IndexingResult
from knowledge.search import SearchResult
from knowledge.utils import CitationValidationError, NoResultsFoundError


@pytest.fixture
def client():
    """TestClient with all singletons mocked — no real DB or Milvus."""
    mock_indexing = MagicMock()
    mock_search = MagicMock()
    mock_citation = MagicMock()
    mock_freshness = MagicMock()
    mock_milvus = MagicMock()

    knowledge_main._indexing_service = mock_indexing
    knowledge_main._search_engine = mock_search
    knowledge_main._citation_engine = mock_citation
    knowledge_main._freshness_tracker = mock_freshness
    knowledge_main._milvus = mock_milvus

    yield TestClient(app), mock_indexing, mock_search, mock_citation, mock_freshness, mock_milvus


# ---------------------------------------------------------------------------
# POST /index/{source_name}
# ---------------------------------------------------------------------------

def test_post_index_returns_indexing_response(client):
    tc, mock_indexing, *_ = client
    sig_result = IndexingResult(attempted=3, indexed=2, skipped=1, failed=0)
    doc_result = IndexingResult(attempted=1, indexed=1, skipped=0, failed=0)
    mock_indexing.index_for_source.return_value = sig_result
    mock_indexing.index_documents_for_source.return_value = doc_result

    resp = tc.post("/index/JIRA")
    assert resp.status_code == 200
    data = resp.json()
    assert data["attempted"] == 4
    assert data["indexed"] == 3
    assert data["skipped"] == 1
    assert data["failed"] == 0


# ---------------------------------------------------------------------------
# POST /search
# ---------------------------------------------------------------------------

def test_post_search_returns_results(client):
    tc, _, mock_search, *_ = client
    rid = uuid.uuid4()
    mock_search.search.return_value = [
        SearchResult(
            record_id=rid,
            record_type="SIGNAL",
            source_name="JIRA",
            raw_text="test signal",
            rrf_score=0.02,
        )
    ]

    resp = tc.post("/search", json={"query": "test", "top_k": 5})
    assert resp.status_code == 200
    results = resp.json()
    assert len(results) == 1
    assert results[0]["record_type"] == "SIGNAL"


def test_post_search_returns_404_on_no_results(client):
    tc, _, mock_search, *_ = client
    mock_search.search.side_effect = NoResultsFoundError("no results")

    resp = tc.post("/search", json={"query": "xyz_impossible_12345"})
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /citations
# ---------------------------------------------------------------------------

def test_post_citations_returns_bundle(client):
    tc, _, _, mock_citation, *_ = client
    rid = uuid.uuid4()
    mock_citation.build_citations.return_value = CitationBundle(
        citations=[Citation(marker="[1]", source_name="JIRA", record_id=rid)],
        sources_section="**Sources**\n[1] JIRA | " + str(rid),
    )

    resp = tc.post("/citations", json={
        "search_results": [
            {
                "record_id": str(rid),
                "record_type": "SIGNAL",
                "source_name": "JIRA",
                "raw_text": "test",
                "rrf_score": 0.02,
            }
        ]
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["citations"][0]["marker"] == "[1]"
    assert "Sources" in data["sources_section"]


def test_post_citations_returns_422_on_validation_error(client):
    tc, _, _, mock_citation, *_ = client
    mock_citation.build_citations.side_effect = CitationValidationError("missing source")

    resp = tc.post("/citations", json={
        "search_results": [
            {
                "record_id": str(uuid.uuid4()),
                "record_type": "SIGNAL",
                "source_name": "JIRA",
                "raw_text": "test",
                "rrf_score": 0.01,
            }
        ]
    })
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /freshness
# ---------------------------------------------------------------------------

def test_get_freshness_all(client):
    tc, _, _, _, mock_freshness, _ = client
    mock_freshness.get_all_freshness.return_value = [
        FreshnessStatus(
            source_name="JIRA",
            last_refreshed_at=None,
            is_stale=True,
            display_label="Data freshness unknown",
        )
    ]

    resp = tc.get("/freshness")
    assert resp.status_code == 200
    data = resp.json()
    assert data[0]["source_name"] == "JIRA"
    assert data[0]["is_stale"] is True


def test_get_freshness_single_source(client):
    tc, _, _, _, mock_freshness, _ = client
    mock_freshness.get_freshness.return_value = FreshnessStatus(
        source_name="Confluence",
        last_refreshed_at=None,
        is_stale=False,
        display_label="Data as of 2024-03-15 10:30 UTC",
    )

    resp = tc.get("/freshness/Confluence")
    assert resp.status_code == 200
    data = resp.json()
    assert data["source_name"] == "Confluence"
    assert data["is_stale"] is False
