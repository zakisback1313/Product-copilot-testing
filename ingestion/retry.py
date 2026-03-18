"""
LC-03: Retry mixin and utilities for ingestion connectors.

DP-01: Per-request retry (API connectors) — RetryableHTTPMixin
DP-02: Per-fetch-method retry (KLAS) — per_fetch_retry decorator
"""
import functools
import logging

import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger("ingestion.retry")


class TransientHTTPError(Exception):
    """Raised when a connector receives an HTTP 5xx response. Triggers tenacity retry."""

    def __init__(self, status_code: int, url: str = ""):
        self.status_code = status_code
        self.url = url
        super().__init__(f"HTTP {status_code} from {url}")


class KLASSessionError(Exception):
    """Raised when KLAS login fails or the session is invalidated mid-scrape."""
    pass


def _is_retryable(exc: BaseException) -> bool:
    return isinstance(exc, (requests.exceptions.ConnectionError,
                            requests.exceptions.Timeout,
                            TransientHTTPError))


class RetryableHTTPMixin:
    """
    Mixin providing per-request retry for API-based connectors (DP-01).
    Inheriting classes must set self._timeout = (connect_t, read_t).
    """

    _timeout: tuple

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=32),
        retry=retry_if_exception_type(
            (requests.exceptions.ConnectionError,
             requests.exceptions.Timeout,
             TransientHTTPError)
        ),
        reraise=True,
    )
    def _get_with_retry(self, url: str, session: requests.Session = None, **kwargs) -> requests.Response:
        """GET with tenacity retry on transient errors."""
        http = session or requests
        response = http.get(url, timeout=self._timeout, **kwargs)
        if response.status_code >= 500:
            raise TransientHTTPError(response.status_code, url)
        return response

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=32),
        retry=retry_if_exception_type(
            (requests.exceptions.ConnectionError,
             requests.exceptions.Timeout,
             TransientHTTPError)
        ),
        reraise=True,
    )
    def _post_with_retry(self, url: str, session: requests.Session = None, **kwargs) -> requests.Response:
        """POST with tenacity retry on transient errors."""
        http = session or requests
        response = http.post(url, timeout=self._timeout, **kwargs)
        if response.status_code >= 500:
            raise TransientHTTPError(response.status_code, url)
        return response


def per_fetch_retry(func):
    """
    Decorator for KLAS-style per-fetch-method retry (DP-02).
    Re-runs the entire decorated method (re-establishing the HTTP session)
    on ConnectionError, Timeout, or KLASSessionError.
    Uses longer minimum backoff (5s) because re-login adds overhead.
    """
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=5, max=60),
        retry=retry_if_exception_type(
            (requests.exceptions.ConnectionError,
             requests.exceptions.Timeout,
             KLASSessionError)
        ),
        reraise=True,
    )
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper
