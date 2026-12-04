"""Tests of the zone routes."""

import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user
from app.exceptions import InvalidInputError
from app.main import app
from app.models.account import ZoneRole
from app.models.user import User
from app.routers.zones import operations
from app.services import pdns_service
from app.services.zone_access_service import check_zone_id
from tests.conftest import add_member


@pytest.mark.parametrize(
    ("zone_id", "valid"),
    [
        ("example.org.", True),
        ("0=2F26.2.0.192.in-addr.arpa.", True),  # RFC 2317 zone, "/" escaped
        ("example.org..internal", True),  # zone variant of a view
        ("..", False),  # would reach /servers/localhost
        (".", False),
        ("example org.", False),
    ],
)
def test_check_zone_id(zone_id: str, valid: bool) -> None:
    """Zone ids that would change the PowerDNS API path are refused."""
    if valid:
        check_zone_id(zone_id)
    else:
        with pytest.raises(InvalidInputError) as exc:
            check_zone_id(zone_id)
        assert exc.value.status_code == 422


def test_import_rejects_a_too_large_zone_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """A zone file over the size limit is refused before parsing."""
    calls: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        return httpx.Response(200, json={"name": "example.org.", "rrsets": []})

    monkeypatch.setattr(operations, "MAX_ZONE_FILE_SIZE", 16)
    admin = User(id=1, username="root", is_admin=True)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            files = {"file": ("example.org.zone", b"x" * 17, "text/plain")}
            response = client.post("/api/zones/example.org./import", files=files)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 413
    # The zone was read for the access check, but nothing was written.
    assert calls == ["GET /api/v1/servers/localhost/zones/example.org."]


@pytest.mark.parametrize(
    ("rrsets", "status_code"),
    [
        # LUA is not in the default record types: a manager cannot add one...
        (
            [
                {
                    "changetype": "REPLACE",
                    "name": "x.rr.test.",
                    "type": "LUA",
                    "ttl": 60,
                    "records": [{"content": 'A "ifurlup(...)"'}],
                }
            ],
            403,
        ),
        # ...but may still delete one, along with an allowed change.
        (
            [
                {
                    "changetype": "REPLACE",
                    "name": "x.rr.test.",
                    "type": "A",
                    "ttl": 60,
                    "records": [{"content": "192.0.2.1"}],
                },
                {"changetype": "DELETE", "name": "y.rr.test.", "type": "LUA"},
            ],
            204,
        ),
    ],
)
def test_patch_rrsets_enforces_the_allowed_record_types(
    monkeypatch: pytest.MonkeyPatch,
    rrsets: list[dict[str, object]],
    status_code: int,
) -> None:
    """Outside the allowed record types, only deletions are accepted."""
    account = f"rr-{secrets.token_hex(4)}"
    calls: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "PATCH":
            return httpx.Response(204)
        return httpx.Response(
            200,
            json={
                "id": "rr.test.",
                "name": "rr.test.",
                "kind": "Native",
                "account": account,
                "rrsets": [],
            },
        )

    try:
        with TestClient(app) as client:
            manager = add_member(client, account, ZoneRole.manager)
            app.dependency_overrides[get_current_user] = lambda: manager
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            response = client.patch("/api/zones/rr.test./rrsets", json={"rrsets": rrsets})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status_code
    assert ("PATCH" in calls) == (status_code == 204)


@pytest.mark.parametrize(
    ("name", "parent_account", "status_code"),
    [
        # A zone nested under the zone of another account would hijack its names.
        ("www.Victim.test", "other-account", 403),
        # Nesting under a zone of the same account, or a lookalike name, is fine.
        ("www.victim.test.", None, 201),
        ("notvictim.test.", "other-account", 201),
    ],
)
def test_create_zone_refuses_a_parent_zone_of_another_account(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    parent_account: str | None,
    status_code: int,
) -> None:
    """Only a super admin may create a zone above a zone of another account."""
    account = f"nest-{secrets.token_hex(4)}"
    created: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            created.append(request.url.path)
            return httpx.Response(201, json={"id": name, "name": name, "kind": "Native"})
        return httpx.Response(
            200,
            json=[
                {
                    "id": "victim.test.",
                    "name": "victim.test.",
                    "kind": "Native",
                    "account": parent_account or account,
                }
            ],
        )

    try:
        with TestClient(app) as client:
            admin = add_member(client, account, ZoneRole.admin)
            app.dependency_overrides[get_current_user] = lambda: admin
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            response = client.post("/api/zones", json={"name": name, "account": account})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status_code
    assert bool(created) == (status_code == 201)
