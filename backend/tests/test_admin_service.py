"""Tests of the administration service: the last admin able to sign in is kept."""

import asyncio
import secrets
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.exceptions import ConflictError
from app.main import app
from app.models.oidc_settings import OidcSettings
from app.models.user import User
from app.services import admin_service


def _counts(
    monkeypatch: pytest.MonkeyPatch, *, admins: int, oidc_admins: int, oidc_only: bool
) -> None:
    """Give the service a database with these admins and this OIDC setting."""

    async def count_active_admins(_db: Any) -> int:
        return admins

    async def count_active_oidc_admins(_db: Any) -> int:
        return oidc_admins

    async def get_oidc_settings(_db: Any) -> OidcSettings:
        return OidcSettings(enabled=oidc_only, local_login_disabled=oidc_only)

    monkeypatch.setattr(admin_service, "count_active_admins", count_active_admins)
    monkeypatch.setattr(admin_service, "count_active_oidc_admins", count_active_oidc_admins)
    monkeypatch.setattr(admin_service, "get_oidc_settings", get_oidc_settings)


@pytest.mark.parametrize(
    ("admins", "oidc_admins", "oidc_only", "refused"),
    [
        (1, 0, False, True),  # last active super admin
        (2, 0, False, False),
        (2, 1, True, True),  # last OIDC admin while local login is disabled
        (2, 1, False, False),
        (2, 2, True, False),
    ],
)
def test_last_admin_able_to_sign_in_is_kept(
    monkeypatch: pytest.MonkeyPatch, admins: int, oidc_admins: int, oidc_only: bool, refused: bool
) -> None:
    """Demoting, deactivating or deleting the last admin able to sign in is refused."""
    _counts(monkeypatch, admins=admins, oidc_admins=oidc_admins, oidc_only=oidc_only)
    user = User(username="root", is_admin=True, is_active=True, is_oidc=True)

    async def outcomes() -> list[bool]:
        checks = [
            admin_service.check_user_change(None, user, demoting=True, deactivating=False),  # type: ignore[arg-type]
            admin_service.check_user_change(None, user, demoting=False, deactivating=True),  # type: ignore[arg-type]
        ]
        if admins > 1:  # the deletion only guards the OIDC admins
            checks.append(admin_service.check_user_deletion(None, user))  # type: ignore[arg-type]
        results = []
        for check in checks:
            try:
                await check
                results.append(False)
            except ConflictError:
                results.append(True)
        return results

    assert set(asyncio.run(outcomes())) == {refused}


def test_a_disabled_super_admin_is_not_counted() -> None:
    """A disabled super admin cannot sign in: it must not keep the last active one removable."""

    async def scenario() -> tuple[int, int, int]:
        async with async_session() as db:
            before = await admin_service.count_active_admins(db)
            disabled = await admin_service.create_local_user(
                db, f"disabled-{secrets.token_hex(4)}", "Correct-Horse9", None, True
            )
            await admin_service.update_user(db, disabled, {"is_active": False})
            after_disabled = await admin_service.count_active_admins(db)
            await admin_service.create_local_user(
                db, f"active-{secrets.token_hex(4)}", "Correct-Horse9", None, True
            )
            return before, after_disabled, await admin_service.count_active_admins(db)

    with TestClient(app) as client:
        before, after_disabled, after_active = client.portal.call(scenario)  # type: ignore[union-attr]

    assert after_disabled == before
    assert after_active == before + 1


def test_a_disabled_super_admin_may_be_demoted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Demoting a disabled admin leaves the active admins as they are."""
    _counts(monkeypatch, admins=1, oidc_admins=0, oidc_only=False)
    user = User(username="former", is_admin=True, is_active=False)
    asyncio.run(admin_service.check_user_change(None, user, demoting=True, deactivating=False))  # type: ignore[arg-type]
