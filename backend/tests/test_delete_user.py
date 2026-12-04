"""Deleting a user revokes their personal access tokens."""

import secrets
from datetime import timedelta

from fastapi.testclient import TestClient

from app.database import async_session
from app.dependencies import _user_from_pat
from app.main import app
from app.services import admin_service, token_service


def test_token_of_a_deleted_user_does_not_authenticate_the_next_user() -> None:
    """SQLite reuses the id of the last deleted user: an orphan token would log in as the new one."""

    async def scenario() -> tuple[int, int, object, int]:
        async with async_session() as db:
            first = await admin_service.create_local_user(
                db, f"leaver-{secrets.token_hex(4)}", "Correct-Horse9", None, False
            )
            assert first.id is not None
            first_id = first.id
            _, raw = await token_service.create_token(db, first_id, "ci")
            await admin_service.delete_user(db, first)

            second = await admin_service.create_local_user(
                db, f"newcomer-{secrets.token_hex(4)}", "Correct-Horse9", None, True
            )
            assert second.id is not None
            resolved = await _user_from_pat(db, raw)
            remaining = len(await token_service.list_tokens(db, first_id))
            return first_id, second.id, resolved, remaining

    with TestClient(app) as client:
        first_id, second_id, resolved, remaining = client.portal.call(scenario)  # type: ignore[union-attr]

    assert second_id == first_id  # the id is reused: the case this test guards against
    assert resolved is None
    assert remaining == 0


def test_token_older_than_its_user_is_refused() -> None:
    """A token left by a former owner of the id is refused, even if still stored."""

    async def scenario() -> tuple[object, object]:
        async with async_session() as db:
            user = await admin_service.create_local_user(
                db, f"owner-{secrets.token_hex(4)}", "Correct-Horse9", None, False
            )
            assert user.id is not None
            token, raw = await token_service.create_token(db, user.id, "ci")
            valid = await _user_from_pat(db, raw)
            token.created_at = user.created_at - timedelta(days=1)
            db.add(token)
            await db.commit()
            return valid, await _user_from_pat(db, raw)

    with TestClient(app) as client:
        valid, stale = client.portal.call(scenario)  # type: ignore[union-attr]

    assert valid is not None
    assert stale is None
