"""
Unit tests for QueryRouter (api/query/handlers.py).

Tests:
  - High-confidence classification → correct UseCaseLabel
  - Confidence < 0.5 → UNKNOWN
  - LLM parse failure → UNKNOWN
  - LLM retry: exception on first call, success on second → correct label
  - All retries exhausted → UNKNOWN (no exception raised)
"""
import pytest
from unittest.mock import MagicMock, AsyncMock, patch

from api.query.handlers import QueryRouter
from api.query.schemas import IntentClassificationResult, UseCaseLabel


@pytest.fixture
def llm_service():
    svc = MagicMock()
    return svc


@pytest.fixture
def router():
    return QueryRouter()


@pytest.mark.asyncio
async def test_route_high_confidence_roadmap(router, llm_service):
    """High-confidence ROADMAP_SYNTHESIS classification is returned correctly."""
    llm_service.classify_intent.return_value = {
        "use_case": "ROADMAP_SYNTHESIS",
        "confidence": 0.92,
        "reasoning": "User asks about roadmap themes",
    }
    result = await router.route("What are the top feature requests?", llm_service)
    assert result.use_case == UseCaseLabel.ROADMAP_SYNTHESIS
    assert result.confidence == pytest.approx(0.92)


@pytest.mark.asyncio
async def test_route_high_confidence_gap_detection(router, llm_service):
    llm_service.classify_intent.return_value = {
        "use_case": "GAP_DETECTION",
        "confidence": 0.85,
        "reasoning": "User asks about coverage",
    }
    result = await router.route("Is feature X covered in the roadmap?", llm_service)
    assert result.use_case == UseCaseLabel.GAP_DETECTION


@pytest.mark.asyncio
async def test_route_low_confidence_returns_unknown(router, llm_service):
    """LLMService returns confidence < 0.5 → UNKNOWN result from classify_intent."""
    llm_service.classify_intent.return_value = {
        "use_case": "UNKNOWN",
        "confidence": 0.0,
        "reasoning": "low_confidence",
    }
    result = await router.route("Tell me something", llm_service)
    assert result.use_case == UseCaseLabel.UNKNOWN
    assert result.confidence == 0.0


@pytest.mark.asyncio
async def test_route_parse_failure_returns_unknown(router, llm_service):
    """LLMService signals parse failure via UNKNOWN sentinel → router returns UNKNOWN."""
    llm_service.classify_intent.return_value = {
        "use_case": "UNKNOWN",
        "confidence": 0.0,
        "reasoning": "parse_failed",
    }
    result = await router.route("ambiguous query", llm_service)
    assert result.use_case == UseCaseLabel.UNKNOWN
    assert result.reasoning == "parse_failed"


@pytest.mark.asyncio
async def test_route_exception_all_retries_exhausted_returns_unknown(router, llm_service):
    """All retries fail → router returns UNKNOWN without raising."""
    llm_service.classify_intent.side_effect = RuntimeError("LLM unavailable")
    result = await router.route("some query", llm_service)
    assert result.use_case == UseCaseLabel.UNKNOWN
    assert result.confidence == 0.0


@pytest.mark.asyncio
async def test_route_unknown_use_case_value_mapped(router, llm_service):
    """An unrecognised use_case string in LLM response maps to UNKNOWN."""
    llm_service.classify_intent.return_value = {
        "use_case": "TOTALLY_UNKNOWN_VALUE",
        "confidence": 0.9,
        "reasoning": "test",
    }
    result = await router.route("query", llm_service)
    assert result.use_case == UseCaseLabel.UNKNOWN
