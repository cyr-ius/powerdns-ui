"""Tests of the administration service: the last admin able to sign in is kept."""

import asyncio
from typing import Any

import pytest

from app.exceptions import ConflictError
from app.models.oidc_settings import OidcSettings
from app.models.user import User
from app.services import admin_service


def _counts(
    monkeypatch: pytest.MonkeyPatch, *, admins: int, oidc_admins: int, oidc_only: bool
) -> None:
    """Give the service a database with these admins and this OIDC setting."""

    async def count_admins(_db: Any) -> int:
        return admins

    async def count_active_oidc_admins(_db: Any) -> int:
        return oidc_admins

    async def get_oidc_settings(_db: Any) -> OidcSettings:
        return OidcSettings(enabled=oidc_only, local_login_disabled=oidc_only)

    monkeypatch.setattr(admin_service, "count_admins", count_admins)
    monkeypatch.setattr(admin_service, "count_active_oidc_admins", count_active_oidc_admins)
    monkeypatch.setattr(admin_service, "get_oidc_settings", get_oidc_settings)


@pytest.mark.parametrize(
    ("admins", "oidc_admins", "oidc_only", "refused"),
    [
        (1, 0, False, True),  # last super admin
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
