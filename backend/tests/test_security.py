"""Tests of the security middlewares."""

import asyncio
import secrets

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import engine, init_db
from app.main import app
from app.security import DatabaseRateLimiter


def test_rate_limit_budget_is_shared_between_workers() -> None:
    """Two limiters, as in two Uvicorn workers, count against the same budget."""

    async def scenario() -> list[tuple[bool, int]]:
        await init_db()
        first, second = DatabaseRateLimiter(), DatabaseRateLimiter()
        key = f"test:{secrets.token_hex(4)}"
        try:
            return [await limiter.check(key, 3, 3600) for limiter in (first, second) * 2]
        finally:
            await engine.dispose()

    results = asyncio.run(scenario())
    assert [allowed for allowed, _ in results] == [True, True, True, False]
    assert results[-1][1] >= 1


def test_the_csp_only_trusts_the_application() -> None:
    """Nothing is loaded from, or sent to, another origin."""
    with TestClient(app) as client:
        policy = client.get("/api/health").headers["content-security-policy"]
    assert "http" not in policy
    for directive in ("object-src 'none'", "base-uri 'self'", "form-action 'self'"):
        assert directive in policy


@pytest.mark.parametrize(("trusted_proxies", "https"), [("", False), ("10.0.0.0/8", True)])
def test_forwarded_proto_is_only_read_from_a_trusted_proxy(
    monkeypatch: pytest.MonkeyPatch, trusted_proxies: str, https: bool
) -> None:
    """A client cannot claim HTTPS itself: the Secure flag and HSTS depend on it."""
    monkeypatch.setattr(settings, "trusted_proxies", trusted_proxies)
    with TestClient(app, client=("10.0.0.1", 1234)) as client:
        response = client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
    assert ("strict-transport-security" in response.headers) is https


def test_the_version_is_not_given_without_a_session() -> None:
    """The exact version would help an anonymous user to target an instance."""
    with TestClient(app) as client:
        assert "version" not in client.get("/api/health").json()
        assert client.get("/api/info").status_code == 401
