"""
SecurityHeadersMiddleware — DP-API-05 / SECURITY-04.

Injects the four mandatory security response headers on every outbound
response to prevent common browser-level attacks.
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Adds the following headers to every response:

    * X-Frame-Options: DENY          — clickjacking protection
    * X-Content-Type-Options: nosniff — MIME sniffing protection
    * Strict-Transport-Security      — HTTPS enforcement (1 year)
    * Content-Security-Policy        — default-src 'self' only
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        return response
