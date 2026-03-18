"""
RequestSizeLimitMiddleware — DP-API-07 / SECURITY-05.

Rejects any request whose Content-Length header (or streamed body) exceeds
the configured maximum (default 1 MB = 1_048_576 bytes) with HTTP 413.
"""
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

_MAX_BODY_BYTES: int = 1_048_576  # 1 MB


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """
    Guards against oversized request bodies.

    Checks Content-Length first (fast path); if absent, reads the stream and
    rejects once the accumulated size exceeds the limit.
    """

    def __init__(self, app, max_body_bytes: int = _MAX_BODY_BYTES) -> None:
        super().__init__(app)
        self._max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next) -> Response:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            if int(content_length) > self._max_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": "Request body too large (max 1 MB)."},
                )
        else:
            # Stream-based check for requests without Content-Length
            body = b""
            async for chunk in request.stream():
                body += chunk
                if len(body) > self._max_body_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"detail": "Request body too large (max 1 MB)."},
                    )
            # Re-attach body so downstream handlers can read it
            async def _receive():
                return {"type": "http.request", "body": body, "more_body": False}

            request._receive = _receive  # type: ignore[attr-defined]

        return await call_next(request)
