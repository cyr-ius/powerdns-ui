"""Tests of the administration service: the last admin able to sign in is kept."""

import asyncio
import secrets
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.dependencies import get_current_user
from app.exceptions import ConflictError
from app.main import app
from app.models.account import ZoneRole
from app.models.oidc_settings import OidcSettings
from app.models.user import User
from app.services import admin_service, pdns_service
from tests.conftest import add_member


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


@pytest.mark.parametrize(
    ("taken", "pdns_status", "status_code"),
    [(False, 204, 200), (False, 500, 500), (True, 204, 409)],
)
def test_renaming_an_account_takes_its_zones_along(
    monkeypatch: pytest.MonkeyPatch, taken: bool, pdns_status: int, status_code: int
) -> None:
    """The zones follow the new name; if that fails, the account keeps the former one."""
    old, new = f"old-{secrets.token_hex(4)}", f"new-{secrets.token_hex(4)}"
    moved: list[tuple[str, bytes]] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            zones = [{"id": "a.test.", "account": old}, {"id": "b.test.", "account": "else"}]
            return httpx.Response(200, json=zones)
        moved.append((request.url.path.rsplit("/", 1)[1], request.content))
        return httpx.Response(pdns_status, json={"error": "No"} if pdns_status == 500 else None)

    async def names() -> tuple[bool, bool]:
        async with async_session() as db:
            found = [await admin_service.get_account_by_name(db, name) for name in (old, new)]
            return found[0] is not None, found[1] is not None

    async def account_id() -> int:
        async with async_session() as db:
            account = await admin_service.get_account_by_name(db, old)
            assert account is not None and account.id is not None
            return account.id

    root = User(id=1, username="root", is_admin=True)
    app.dependency_overrides[get_current_user] = lambda: root
    try:
        with TestClient(app) as client:
            add_member(client, old, ZoneRole.admin)
            if taken:
                add_member(client, new, ZoneRole.admin)
            transport = httpx.MockTransport(pdns)
            mock = httpx.AsyncClient(base_url="http://pdns.test", transport=transport)
            monkeypatch.setattr(pdns_service, "_client", mock)
            url = f"/api/admin/accounts/{client.portal.call(account_id)}"  # type: ignore[union-attr]
            response = client.patch(url, json={"name": new})
            known = client.portal.call(names)  # type: ignore[union-attr]
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status_code
    assert known == ((False, True) if status_code == 200 else (True, taken))
    assert moved == ([] if taken else [("a.test.", b'{"account":"%s"}' % new.encode())])


@pytest.mark.parametrize(("role", "status_code"), [(ZoneRole.manager, 403), (ZoneRole.admin, 200)])
def test_only_account_admins_list_the_users(role: ZoneRole, status_code: int) -> None:
    """The list serves the member picker, which only the account admins have."""
    try:
        with TestClient(app) as client:
            user = add_member(client, f"list-{secrets.token_hex(4)}", role)
            app.dependency_overrides[get_current_user] = lambda: user
            assert client.get("/api/zones/users").status_code == status_code
    finally:
        app.dependency_overrides.clear()
