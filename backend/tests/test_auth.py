"""Tests of the local login."""

import secrets

import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.main import app
from app.services import auth_service


def test_login_with_a_too_long_password_is_refused() -> None:
    """A password longer than bcrypt's 72 bytes fails the login, not the server."""
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "a" * 100})
    assert response.status_code == 401


def test_verify_password_refuses_more_than_72_bytes() -> None:
    """The 73rd byte would otherwise make bcrypt raise ValueError."""
    hashed = auth_service.hash_password("Correct-Horse9")
    assert auth_service.verify_password("Correct-Horse9", hashed) is True
    assert auth_service.verify_password("x" * 73, hashed) is False


def test_theme_is_remembered_per_user() -> None:
    """The theme chosen by a user is kept on the server and returned by /me."""
    username, password = f"theme-{secrets.token_hex(4)}", "Correct-Horse9"

    async def create() -> None:
        async with async_session() as db:
            await auth_service.create_user(db, username, password)

    with TestClient(app) as client:
        client.portal.call(create)  # type: ignore[union-attr]
        client.post("/api/auth/login", json={"username": username, "password": password})
        assert client.get("/api/auth/me").json()["theme"] == "auto"
        assert client.put("/api/auth/me/theme", json={"theme": "dark"}).status_code == 204
        assert client.put("/api/auth/me/theme", json={"theme": "pink"}).status_code == 422
        assert client.get("/api/auth/me").json()["theme"] == "dark"


@pytest.mark.parametrize(
    "configured",
    [
        "https://idp.example.test/realms/ops",
        "https://idp.example.test/realms/ops/",
        "https://idp.example.test/realms/ops/.well-known/openid-configuration",
    ],
)
def test_oidc_issuer_or_discovery_url(configured: str) -> None:
    """OIDC_ISSUER takes an issuer; the former full discovery URL still works."""
    assert auth_service.discovery_document_url(configured) == (
        "https://idp.example.test/realms/ops/.well-known/openid-configuration"
    )
