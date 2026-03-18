"""
Unit tests for QueryOrchestrationService (api/query/query_service.py).

Tests:
  - UNKNOWN intent → clarification response with empty citations
  - Knowledge unavailable (all retries exhausted) → graceful response
  - LLM unavailable → graceful response
  - No search results → no-results response
  - Successful query → QueryResponse with use_case set
  - Error rate counter: 3 failures fire alert webhook; counter clears after alert
"""
import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime, timezone

from api.query.query_service import QueryOrchestrationService
from api.query.schemas import (
    IntentClassificationResult,
    QueryRequest,
    QueryResponse,
    SearchChunk,
    UseCaseLabel,
)
from api.utils import KnowledgeUnavailableError, LLMUnavailableError


def _make_service(
    classify_use_case=UseCaseLabel.ROADMAP_SYNTHESIS,
    classify_confidence=0.9,
    search_chunks=None,
    synthesize_text="Synthesised response.",
    freshness_records=None,
    alert_webhook_url=None,
):
    """Build a QueryOrchestrationService with mocked dependencies."""
    llm_service = MagicMock()
    llm_service.classify_intent.return_value = {
        "use_case": classify_use_case.value,
        "confidence": classify_confidence,
        "reasoning": "test",
    }
    llm_service.synthesize.return_value = synthesize_text

    search_engine = MagicMock()
    search_engine.search.return_value = search_chunks or [
        SearchChunk(
            chunk_id="c1",
            source_id="s1",
            source_type="JIRA_JSD",
            content="sample content",
            score=0.9,
        ).model_dump()
    ]

    citation_engine = MagicMock()
    citation_engine.build_citations.return_value = MagicMock(citations=[], sources_section="")

    freshness_tracker = MagicMock()
    freshness_tracker.get_all_freshness.return_value = freshness_records or []

    template = MagicMock()
    template.render.return_value = "rendered prompt"
    prompt_templates = {
        "roadmap_synthesis": template,
        "gap_detection": template,
        "lost_deal_analysis": template,
        "executive_insights": template,
    }

    svc = QueryOrchestrationService(
        llm_service=llm_service,
        search_engine=search_engine,
        citation_engine=citation_engine,
        freshness_tracker=freshness_tracker,
        prompt_templates=prompt_templates,
    )
    if alert_webhook_url:
        svc._alert_webhook_url = alert_webhook_url
    return svc


@pytest.mark.asyncio
async def test_unknown_intent_returns_clarification():
    """UNKNOWN intent → clarification response with no citations."""
    svc = _make_service(classify_use_case=UseCaseLabel.UNKNOWN, classify_confidence=0.0)
    response = await svc.handle(QueryRequest(query="What is the meaning of life?"))
    assert isinstance(response, QueryResponse)
    assert response.use_case == UseCaseLabel.UNKNOWN
    assert response.citations == []
    assert "not sure" in response.response_text.lower() or "try asking" in response.response_text.lower()


@pytest.mark.asyncio
async def test_knowledge_unavailable_returns_graceful_response():
    """All search retries fail → KnowledgeUnavailableError → graceful response."""
    svc = _make_service()
    svc._search.search.side_effect = RuntimeError("Milvus down")
    response = await svc.handle(QueryRequest(query="Top signals?"))
    assert "temporarily unavailable" in response.response_text.lower()
    assert response.citations == []


@pytest.mark.asyncio
async def test_llm_unavailable_returns_graceful_response():
    """Synthesis retries fail → LLMUnavailableError → graceful response."""
    svc = _make_service()
    svc._llm.synthesize.side_effect = RuntimeError("LLM timeout")
    response = await svc.handle(QueryRequest(query="Roadmap themes?"))
    assert "temporarily unavailable" in response.response_text.lower()


@pytest.mark.asyncio
async def test_no_search_results_returns_no_results_response():
    """Empty search results → no-results response (BR-LLM05)."""
    svc = _make_service(search_chunks=[])
    response = await svc.handle(QueryRequest(query="Anything?"))
    assert "no relevant information" in response.response_text.lower()
    assert response.citations == []


@pytest.mark.asyncio
async def test_successful_query_returns_response_with_use_case():
    """Happy path: successful query returns QueryResponse with correct use_case."""
    svc = _make_service(
        classify_use_case=UseCaseLabel.ROADMAP_SYNTHESIS,
        synthesize_text="Top themes: stability, performance.",
    )
    response = await svc.handle(QueryRequest(query="What are the top roadmap themes?"))
    assert isinstance(response, QueryResponse)
    assert response.use_case == UseCaseLabel.ROADMAP_SYNTHESIS
    assert "themes" in response.response_text.lower()


@pytest.mark.asyncio
async def test_error_counter_fires_alert_at_threshold():
    """3 failures within window fire the alert webhook; counter clears after alert."""
    svc = _make_service(alert_webhook_url="http://alerts.example.com/webhook")
    svc._alert_threshold = 3
    svc._llm.synthesize.side_effect = RuntimeError("LLM down")

    fired_alerts = []
    original_fire = svc._fire_alert
    def mock_fire():
        fired_alerts.append(1)
    svc._fire_alert = mock_fire

    # 3 failing queries should trigger the alert
    for _ in range(3):
        await svc.handle(QueryRequest(query="query"))

    assert len(fired_alerts) == 1
    # Counter should be cleared after alert
    assert len(svc._failure_timestamps) == 0


@pytest.mark.asyncio
async def test_error_counter_does_not_fire_below_threshold():
    """2 failures below threshold of 3 → no alert fired."""
    svc = _make_service()
    svc._alert_threshold = 3
    svc._llm.synthesize.side_effect = RuntimeError("LLM down")

    fired_alerts = []
    svc._fire_alert = lambda: fired_alerts.append(1)

    for _ in range(2):
        await svc.handle(QueryRequest(query="query"))

    assert len(fired_alerts) == 0
    assert len(svc._failure_timestamps) == 2
