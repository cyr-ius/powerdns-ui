"""Tests of the catalog zone routes."""

import secrets
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user
from app.main import app
from app.models.account import ZoneRole
from app.services import pdns_service
from tests.conftest import add_member


def _call(
    monkeypatch: pytest.MonkeyPatch,
    role: ZoneRole,
    catalog_account: str | None,
    method: str,
    path: str,
    body: dict[str, Any] | None = None,
) -> tuple[int, list[str]]:
    """Call a catalog route as a member of the account owning ``member.test.``."""
    account = f"cat-{secrets.token_hex(4)}"
    zones = {
        "catalog.test.": ("Producer", catalog_account or account),
        "member.test.": ("Native", account),
        "consumer.test.": ("Consumer", account),
    }
    writes: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            writes.append(request.method)
            if request.method == "POST":
                return httpx.Response(201, json={"id": "n.", "name": "n.", "kind": "Native"})
            return httpx.Response(204)
        if request.url.path.endswith("/zones"):
            return httpx.Response(200, json=[])
        name = request.url.path.rsplit("/", 1)[-1]
        kind, owner = zones[name]
        return httpx.Response(200, json={"id": name, "name": name, "kind": kind, "account": owner})

    try:
        with TestClient(app) as client:
            user = add_member(client, account, role)
            app.dependency_overrides[get_current_user] = lambda: user
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            response = client.request(method, path, json=body and body | {"account": account})
    finally:
        app.dependency_overrides.clear()
    return response.status_code, writes


@pytest.mark.parametrize(
    ("role", "catalog_account", "method", "path", "status_code"),
    [
        # A read-only member cannot delete the catalog of its account.
        (ZoneRole.viewer, None, "DELETE", "/api/catalogues/catalog.test.", 403),
        (ZoneRole.admin, None, "DELETE", "/api/catalogues/catalog.test.", 204),
        # An account admin cannot put its zone in the catalog of another account.
        (
            ZoneRole.admin,
            "other-account",
            "POST",
            "/api/catalogues/catalog.test./members/member.test.",
            403,
        ),
        (
            ZoneRole.admin,
            None,
            "POST",
            "/api/catalogues/catalog.test./members/member.test.",
            204,
        ),
        # A read-only member cannot take its zone out of a catalog.
        (
            ZoneRole.viewer,
            None,
            "DELETE",
            "/api/catalogues/catalog.test./members/member.test.",
            403,
        ),
        # A zone that is not a producer catalog is not deleted as one.
        (ZoneRole.admin, None, "DELETE", "/api/catalogues/member.test.", 404),
        # An id that would change the PowerDNS API path never reaches it.
        (ZoneRole.admin, None, "DELETE", "/api/catalogues/bad%20zone", 422),
        (
            ZoneRole.admin,
            None,
            "POST",
            "/api/catalogues/catalog.test./members/bad%20zone",
            422,
        ),
    ],
)
def test_catalog_writes_need_the_account_admin_role(
    monkeypatch: pytest.MonkeyPatch,
    role: ZoneRole,
    catalog_account: str | None,
    method: str,
    path: str,
    status_code: int,
) -> None:
    """Creating or deleting a catalog, or changing its members, needs the account admin role."""
    status, writes = _call(monkeypatch, role, catalog_account, method, path)
    assert status == status_code
    assert bool(writes) == (status_code == 204)


@pytest.mark.parametrize(("catalog_account", "allowed"), [("other-account", False), (None, True)])
@pytest.mark.parametrize(
    ("method", "path", "name"),
    [
        ("PUT", "/api/zones/member.test.", "member.test."),
        ("POST", "/api/zones", "new.test."),
        ("POST", "/api/catalogues", "new.test."),
    ],
)
def test_zone_writes_cannot_join_the_catalog_of_another_account(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    name: str,
    catalog_account: str | None,
    allowed: bool,
) -> None:
    """The ``catalog`` field of a zone follows the same rule as the member routes."""
    body = {"name": name, "kind": "Native", "catalog": "catalog.test."}
    status, writes = _call(monkeypatch, ZoneRole.admin, catalog_account, method, path, body)
    assert (status < 300) == allowed
    assert status < 300 or status == 403
    assert bool(writes) == allowed


@pytest.mark.parametrize(
    ("method", "path", "name", "kind"),
    [
        ("POST", "/api/catalogues/consumers", "new.test.", "Consumer"),
        # The zone routes take any kind, and PowerDNS ignores its case.
        ("POST", "/api/zones", "new.test.", "Consumer"),
        ("POST", "/api/zones", "new.test.", "cONSUMER"),
        ("PUT", "/api/zones/member.test.", "member.test.", "consumer"),
        # An existing consumer cannot be pointed at another primary.
        ("PUT", "/api/zones/consumer.test.", "consumer.test.", "Consumer"),
        ("PUT", "/api/zones/consumer.test.", "consumer.test.", "Native"),
    ],
)
def test_consumer_catalogs_are_reserved_to_super_admins(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str, name: str, kind: str
) -> None:
    """The primary of a consumer creates zones of any name and account on the server."""
    body = {"name": name, "kind": kind, "masters": ["192.0.2.1"]}
    assert _call(monkeypatch, ZoneRole.admin, None, method, path, body) == (403, [])
