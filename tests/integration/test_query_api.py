"""
Integration tests for the Query API (api/main.py).

Uses FastAPI TestClient with mocked app.state services.
Tests verify HTTP contract: status codes, response shape, validation errors.

Note: These tests do NOT hit real PostgreSQL/Milvus/LLM services.
      All service calls are mocked via app.state injection.
"""
import pytest
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from api.query.schemas import (
    Citation,
    FreshnessWarning,
    QueryResponse,
    UseCaseLabel,
)
from api.admin.schemas import AdminSourceStatus, PipelineMetrics, RefreshResult


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_query_service():
    svc = MagicMock()
    svc.handle = MagicMock(
        return_value=QueryResponse(
            response_text="Top themes: stability.",
            citations=[],
            freshness_label="Up to date",
            freshness_warnings=[],
            use_case=UseCaseLabel.ROADMAP_SYNTHESIS,
        )
    )
    return svc


@pytest.fixture
def mock_admin_service():
    svc = MagicMock()
    svc.get_sources_status.return_value = [
        AdminSourceStatus(
            source_name="JIRA_JSD",
            display_name="JIRA Service Desk",
        )
    ]
    svc.get_pipeline_metrics.return_value = PipelineMetrics()
    svc.trigger_refresh.return_value = RefreshResult(
        source_name="SALESFORCE",
        status="triggered",
        message="OK",
    )
    return svc


@pytest.fixture
def client(mock_query_service, mock_admin_service):
    """TestClient with all real startup logic bypassed via app.state injection."""
    from api.main import app

    # Inject mock services directly into app.state (bypasses startup event)
    app.state.query_service = mock_query_service
    app.state.admin_service = mock_admin_service
    app.state.indexing_service = MagicMock()

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


# ---------------------------------------------------------------------------
# POST /query
# ---------------------------------------------------------------------------

def test_post_query_valid_request_returns_200(client, mock_query_service):
    """Valid QueryRequest → HTTP 200 with QueryResponse structure."""
    # mock handle is sync MagicMock; wrap for async
    import asyncio
    from api.query.schemas import QueryResponse, UseCaseLabel
    mock_query_service.handle = MagicMock(
        return_value=QueryResponse(
            response_text="Synthesis result.",
            use_case=UseCaseLabel.ROADMAP_SYNTHESIS,
        )
    )
    # Patch to async
    async def async_handle(req):
        return mock_query_service.handle(req)
    mock_query_service.handle = async_handle

    resp = client.post("/query/", json={"query": "What are the top roadmap themes?"})
    assert resp.status_code == 200
    data = resp.json()
    assert "response_text" in data
    assert "use_case" in data


def test_post_query_blank_query_returns_422(client):
    """Blank query string → HTTP 422 validation error."""
    resp = client.post("/query/", json={"query": "   "})
    # strip_whitespace=True makes "   " become "" which is min_length=1 violation
    assert resp.status_code == 422


def test_post_query_too_long_returns_422(client):
    """Query > 500 chars → HTTP 422 validation error."""
    resp = client.post("/query/", json={"query": "x" * 501})
    assert resp.status_code == 422


def test_post_query_empty_string_returns_422(client):
    """Empty string query → HTTP 422."""
    resp = client.post("/query/", json={"query": ""})
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# GET /admin/sources
# ---------------------------------------------------------------------------

def test_get_admin_sources_returns_200(client):
    """GET /admin/sources → HTTP 200 with list of AdminSourceStatus."""
    resp = client.get("/admin/sources")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) >= 1
    assert "source_name" in data[0]


# ---------------------------------------------------------------------------
# GET /admin/metrics
# ---------------------------------------------------------------------------

def test_get_admin_metrics_returns_200(client):
    """GET /admin/metrics → HTTP 200 with PipelineMetrics structure."""
    resp = client.get("/admin/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert "alert_level" in data
    assert "total_signals_ingested" in data


# ---------------------------------------------------------------------------
# POST /admin/sources/{source}/refresh
# ---------------------------------------------------------------------------

def test_post_admin_refresh_returns_202(client):
    """POST /admin/sources/SALESFORCE/refresh → HTTP 202."""
    resp = client.post("/admin/sources/SALESFORCE/refresh")
    assert resp.status_code == 202


def test_post_admin_refresh_rate_limited_returns_429(client, mock_admin_service):
    """Rate-limited source → HTTP 429."""
    from datetime import datetime, timedelta, timezone
    mock_admin_service.trigger_refresh.return_value = RefreshResult(
        source_name="SALESFORCE",
        status="rate_limited",
        next_eligible_at=datetime.now(tz=timezone.utc) + timedelta(minutes=5),
        message="Rate limit active.",
    )
    resp = client.post("/admin/sources/SALESFORCE/refresh")
    assert resp.status_code == 429


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

def test_health_returns_200(client):
    """GET /health → HTTP 200 with {"status": "ok"}."""
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
