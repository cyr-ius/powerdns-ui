"""Tests of the security middlewares."""

import asyncio
import secrets

from app.database import engine, init_db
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
