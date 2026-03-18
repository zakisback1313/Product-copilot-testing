"""
Unit tests for API middleware (api/middleware/).

Tests:
  - SecurityHeadersMiddleware: response includes all 4 required headers
  - RequestSizeLimitMiddleware: body > 1 MB → HTTP 413
  - RequestSizeLimitMiddleware: body ≤ 1 MB → passes through (200)
  - StructuredLoggingMiddleware: request body NOT in log output
  - StructuredLoggingMiddleware: method/path/status/duration ARE logged
"""
import pytest
from unittest.mock import patch, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.middleware.security_headers import SecurityHeadersMiddleware
from api.middleware.request_size import RequestSizeLimitMiddleware
from api.middleware.logging_middleware import StructuredLoggingMiddleware


def _make_app(*middleware_classes, body_echo=False):
    """Create a minimal FastAPI app with the given middleware applied."""
    app = FastAPI()
    for cls in middleware_classes:
        app.add_middleware(cls)

    @app.get("/ping")
    async def ping():
        return {"ok": True}

    @app.post("/echo")
    async def echo(body: dict):
        return body

    return app


# ---------------------------------------------------------------------------
# SecurityHeadersMiddleware
# ---------------------------------------------------------------------------

def test_security_headers_present():
    app = _make_app(SecurityHeadersMiddleware)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/ping")
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "max-age=31536000" in resp.headers["strict-transport-security"]
    assert "default-src 'self'" in resp.headers["content-security-policy"]


# ---------------------------------------------------------------------------
# RequestSizeLimitMiddleware
# ---------------------------------------------------------------------------

def test_request_size_limit_large_body_returns_413():
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=100)

    @app.post("/data")
    async def data(request):
        body = await request.body()
        return {"len": len(body)}

    client = TestClient(app, raise_server_exceptions=False)
    # Send 200 bytes — exceeds limit of 100
    resp = client.post(
        "/data",
        content=b"x" * 200,
        headers={"content-type": "application/octet-stream", "content-length": "200"},
    )
    assert resp.status_code == 413


def test_request_size_limit_small_body_passes():
    app = FastAPI()
    app.add_middleware(RequestSizeLimitMiddleware, max_body_bytes=1_048_576)

    @app.get("/ok")
    async def ok():
        return {"ok": True}

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/ok")
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# StructuredLoggingMiddleware
# ---------------------------------------------------------------------------

def test_logging_middleware_logs_method_path_status_duration(caplog):
    import logging
    app = _make_app(StructuredLoggingMiddleware)
    client = TestClient(app, raise_server_exceptions=False)

    with patch("api.middleware.logging_middleware._logger") as mock_log:
        resp = client.get("/ping")
        assert resp.status_code == 200
        assert mock_log.info.called
        log_call_args = mock_log.info.call_args
        # Format: method=%s path=%s status=%s duration_ms=%s
        assert "GET" in str(log_call_args)
        assert "/ping" in str(log_call_args)
        assert "200" in str(log_call_args)
        # duration_ms should be present in kwargs/args
        all_args = str(log_call_args)
        assert "duration_ms" in all_args


def test_logging_middleware_does_not_log_request_body():
    """
    Request body (which may contain PII / query text) must NOT appear in log output.
    StructuredLoggingMiddleware only logs method, path, status, duration_ms.
    """
    app = FastAPI()
    app.add_middleware(StructuredLoggingMiddleware)

    @app.post("/query")
    async def query_endpoint(request):
        from fastapi.responses import JSONResponse
        return JSONResponse({"ok": True})

    secret_body = b'{"query": "secret sensitive information"}'

    with patch("api.middleware.logging_middleware._logger") as mock_log:
        client = TestClient(app, raise_server_exceptions=False)
        client.post(
            "/query",
            content=secret_body,
            headers={"content-type": "application/json"},
        )
        for log_call in mock_log.info.call_args_list:
            all_args = str(log_call)
            assert "secret sensitive information" not in all_args
            assert "query" not in all_args.lower().replace("/query", "")
