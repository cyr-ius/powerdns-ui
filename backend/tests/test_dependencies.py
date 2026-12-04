"""Tests of the password policy and of the personal access tokens."""

import asyncio
import secrets

import pytest

from app.database import async_session, engine, init_db
from app.dependencies import password_meets_policy
from app.services import auth_service, token_service


@pytest.mark.parametrize(
    ("password", "expected"),
    [
        ("Correct-Horse9", True),
        ("Short-Pass9", False),  # 11 characters
        ("correct-horse9", False),  # no uppercase letter
        ("CORRECT-HORSE9", False),  # no lowercase letter
        ("Correct-Horse", False),  # no digit
        ("CorrectHorse99", False),  # no symbol
    ],
)
def test_password_policy(password: str, expected: bool) -> None:
    """Each rule of the policy is enforced."""
    assert password_meets_policy(password) is expected


def test_password_policy_rejects_more_than_72_bytes() -> None:
    """bcrypt hashes at most 72 bytes: a longer password cannot be stored."""
    assert password_meets_policy("Aa1-" + "x" * 68) is True  # 72 bytes
    assert password_meets_policy("Aa1-" + "x" * 69) is False  # 73 bytes
    assert password_meets_policy("Aa1-" + "é" * 35) is False  # 74 bytes, 39 characters


def test_personal_access_token_records_its_last_use() -> None:
    """A token used to authenticate shows when it was last used."""

    async def scenario() -> tuple[object, object]:
        await init_db()
        try:
            async with async_session() as db:
                user = await auth_service.create_user(db, f"pat-{secrets.token_hex(4)}")
                token, raw = await token_service.create_token(db, user.id, "ci")  # type: ignore[arg-type]
                before = token.last_used_at
                used = await token_service.verify_token(db, raw)
                return before, used.last_used_at if used else None
        finally:
            await engine.dispose()

    before, after = asyncio.run(scenario())
    assert before is None
    assert after is not None
