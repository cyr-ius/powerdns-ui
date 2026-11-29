"""Tests of the local login."""

from fastapi.testclient import TestClient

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
