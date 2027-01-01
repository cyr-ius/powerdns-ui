"""Tests of the security middlewares."""

import asyncio
import secrets

from fastapi.testclient import TestClient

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
