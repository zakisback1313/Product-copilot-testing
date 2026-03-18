"""Unit tests for LLMService (LC-ENC-01)."""

import os
from unittest.mock import MagicMock, patch

import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError

from llm.llm_service import LLMService


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv("TRUEFOUNDRY_BASE_URL", "https://test.example.com")
    monkeypatch.setenv("TRUEFOUNDRY_API_KEY", "test-key")
    monkeypatch.setenv("TRUEFOUNDRY_EMBEDDING_MODEL", "text-embedding-ada-002")


def _make_completion_response(content: str):
    mock_msg = MagicMock()
    mock_msg.content = content
    mock_choice = MagicMock()
    mock_choice.message = mock_msg
    mock_resp = MagicMock()
    mock_resp.choices = [mock_choice]
    return mock_resp


def _make_embedding_response(embedding: list[float]):
    mock_data = MagicMock()
    mock_data.embedding = embedding
    mock_resp = MagicMock()
    mock_resp.data = [mock_data]
    return mock_resp


def test_complete_returns_string():
    svc = LLMService()
    svc._client.chat.completions.create = MagicMock(
        return_value=_make_completion_response("BUG")
    )
    result = svc.complete("classify this")
    assert result == "BUG"


def test_complete_retries_on_timeout():
    """Should succeed on second attempt after APITimeoutError."""
    svc = LLMService()
    call_count = 0

    def side_effect(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise APITimeoutError(request=MagicMock())
        return _make_completion_response("ENHANCEMENT")

    svc._client.chat.completions.create = MagicMock(side_effect=side_effect)
    result = svc.complete("classify this")
    assert result == "ENHANCEMENT"
    assert call_count == 2


def test_complete_raises_after_max_retries():
    """Should raise after 3 attempts (1 + 2 retries)."""
    svc = LLMService()
    svc._client.chat.completions.create = MagicMock(
        side_effect=APITimeoutError(request=MagicMock())
    )
    with pytest.raises(APITimeoutError):
        svc.complete("classify this")


def test_get_embedding_returns_float_list():
    svc = LLMService()
    expected = [0.1, 0.2, 0.3]
    svc._client.embeddings.create = MagicMock(
        return_value=_make_embedding_response(expected)
    )
    result = svc.get_embedding("some text")
    assert result == expected


def test_client_timeout_is_15():
    svc = LLMService()
    assert svc._client.timeout == 15.0
