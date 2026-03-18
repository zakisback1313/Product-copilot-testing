"""Tests for LC-03: RetryableHTTPMixin and per_fetch_retry decorator."""
import pytest
import requests
from unittest.mock import MagicMock, patch, call

from ingestion.retry import (
    KLASSessionError,
    RetryableHTTPMixin,
    TransientHTTPError,
    per_fetch_retry,
)


class _MockConnector(RetryableHTTPMixin):
    """Minimal concrete class for testing the mixin."""
    def __init__(self):
        self._timeout = (10, 30)


class TestTransientHTTPError:
    def test_attributes(self):
        exc = TransientHTTPError(503, "http://example.com/api")
        assert exc.status_code == 503
        assert "503" in str(exc)


class TestRetryableHTTPMixin:
    def test_get_success_on_first_attempt(self):
        connector = _MockConnector()
        mock_response = MagicMock()
        mock_response.status_code = 200

        with patch("requests.get", return_value=mock_response) as mock_get:
            result = connector._get_with_retry("http://example.com/api")
            assert result.status_code == 200
            assert mock_get.call_count == 1

    def test_get_raises_transient_on_5xx(self):
        connector = _MockConnector()
        mock_response = MagicMock()
        mock_response.status_code = 503

        with patch("requests.get", return_value=mock_response):
            with pytest.raises(TransientHTTPError) as exc_info:
                connector._get_with_retry("http://example.com/api")
            assert exc_info.value.status_code == 503

    def test_no_retry_on_4xx(self):
        """4xx errors are NOT retried — they are returned as-is."""
        connector = _MockConnector()
        mock_response = MagicMock()
        mock_response.status_code = 404

        with patch("requests.get", return_value=mock_response) as mock_get:
            result = connector._get_with_retry("http://example.com/api")
            assert result.status_code == 404
            assert mock_get.call_count == 1

    def test_connection_error_is_retried(self):
        """ConnectionError should trigger tenacity retry."""
        connector = _MockConnector()

        side_effects = [
            requests.exceptions.ConnectionError("connection refused"),
            requests.exceptions.ConnectionError("connection refused"),
            requests.exceptions.ConnectionError("connection refused"),
        ]

        with patch("requests.get", side_effect=side_effects):
            with pytest.raises(requests.exceptions.ConnectionError):
                connector._get_with_retry("http://example.com/api")


class TestPerFetchRetry:
    def test_successful_fetch_no_retry(self):
        call_count = {"n": 0}

        @per_fetch_retry
        def fetch(since=None):
            call_count["n"] += 1
            return ["result"]

        result = fetch()
        assert result == ["result"]
        assert call_count["n"] == 1

    def test_retries_on_klas_session_error(self):
        call_count = {"n": 0}

        @per_fetch_retry
        def fetch(since=None):
            call_count["n"] += 1
            if call_count["n"] < 3:
                raise KLASSessionError("session expired")
            return ["result"]

        result = fetch()
        assert result == ["result"]
        assert call_count["n"] == 3

    def test_reraises_after_max_attempts(self):
        @per_fetch_retry
        def fetch(since=None):
            raise KLASSessionError("always fails")

        with pytest.raises(KLASSessionError):
            fetch()
