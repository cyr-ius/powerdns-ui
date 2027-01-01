"""Tests of the application exceptions and their HTTP handlers."""

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.exceptions import (
    AppError,
    ConflictError,
    NotFoundError,
    OidcAccountConflictError,
    PermissionDeniedError,
    app_error_handler,
    unexpected_error_handler,
)
from app.main import app as fastapi_app
from app.services.pdns_service import pdns_error_detail


def _client() -> TestClient:
    """Return a client of a small app that raises the exceptions under test."""
    app = FastAPI()
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(Exception, unexpected_error_handler)

    @app.get("/app-error/{kind}")
    async def raise_app_error(kind: str) -> None:
        """Raise the application error named by the path."""
        errors: dict[str, AppError] = {
            "base": AppError("bad input"),
            "not-found": NotFoundError("no such zone"),
            "conflict": ConflictError("already exists"),
            "forbidden": PermissionDeniedError("not allowed"),
            "oidc-conflict": OidcAccountConflictError("username taken"),
        }
        raise errors[kind]

    @app.get("/crash")
    async def crash() -> None:
        """Raise an unexpected error carrying an internal detail."""
        raise RuntimeError("SELECT secret FROM users")

    return TestClient(app, raise_server_exceptions=False)


def test_main_app_registers_the_handlers() -> None:
    """The real application turns both kinds of errors into responses."""
    assert fastapi_app.exception_handlers[AppError] is app_error_handler
    assert fastapi_app.exception_handlers[Exception] is unexpected_error_handler


@pytest.mark.parametrize(
    ("kind", "status_code", "detail"),
    [
        ("base", 400, "bad input"),
        ("not-found", 404, "no such zone"),
        ("conflict", 409, "already exists"),
        ("forbidden", 403, "not allowed"),
        ("oidc-conflict", 409, "username taken"),
    ],
)
def test_app_error_is_returned_with_its_status(kind: str, status_code: int, detail: str) -> None:
    """An application error keeps its status code and its message."""
    response = _client().get(f"/app-error/{kind}")
    assert response.status_code == status_code
    assert response.json() == {"detail": detail}


def test_unexpected_error_hides_the_exception(caplog: pytest.LogCaptureFixture) -> None:
    """An unexpected error returns a neutral message and is logged server-side."""
    response = _client().get("/crash")
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "SELECT" not in response.text
    assert "Unhandled error on GET '/crash'" in caplog.text


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        (b'{"error": "Domain already exists"}', "Domain already exists"),
        (b"<html>Bad gateway</html>", "PowerDNS API error (HTTP 409)"),
    ],
)
def test_pdns_error_detail_never_names_the_internal_url(body: bytes, detail: str) -> None:
    """The client gets the PowerDNS message, never str(exc) and its internal URL."""
    request = httpx.Request("GET", "http://pdns.internal:8081/api/v1/servers/localhost")
    response = httpx.Response(409, content=body, request=request)
    exc = httpx.HTTPStatusError("conflict", request=request, response=response)
    assert pdns_error_detail(exc) == detail
