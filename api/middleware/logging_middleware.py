"""
StructuredLoggingMiddleware — DP-API-06 / SECURITY-03.

Logs method, path, response status, and wall-clock duration for every
request. Request bodies and query parameters are intentionally NEVER logged
to prevent accidental PII / credential leakage.
"""
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from api.utils import get_logger

_logger = get_logger("api.middleware.logging")


class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    """
    Per-request structured log entry at INFO level.
    Format: method=POST path=/query status=200 duration_ms=123
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        t0 = time.perf_counter()
        response: Response = await call_next(request)
        duration_ms = int((time.perf_counter() - t0) * 1000)
        _logger.info(
            "request completed method=%s path=%s status=%s duration_ms=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response
