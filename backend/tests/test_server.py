"""Tests of the server routes: status, global search, statistics and cache flush."""

import secrets

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.dependencies import get_current_user
from app.main import app
from app.models.account import ZoneRole
from app.models.user import User
from app.services import pdns_service
from tests.conftest import add_member

_ADVISORY = (
    'msg="PowerDNS Security Update Mandatory" subsystem="secpoll" prio="Error" '
    'status="Upgrade now, see '
    'https://doc.powerdns.com/authoritative/security-advisories/powerdns-advisory-2026-14.html"'
)


def _get_status(
    monkeypatch: pytest.MonkeyPatch,
    user: User | None,
    pdns_status: int,
    security_status: str = "1",
) -> httpx.Response:
    def pdns(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/statistics"):
            if request.url.params.get("includerings") == "true":
                ring = [{"name": _ADVISORY, "value": "1"}] if security_status != "1" else []
                return httpx.Response(
                    200,
                    json=[{"name": "logmessages", "type": "RingStatisticItem", "value": ring}],
                )
            return httpx.Response(
                200,
                json=[
                    {"name": "security-status", "type": "StatisticItem", "value": security_status}
                ],
            )
        return httpx.Response(pdns_status, json={"version": "5.0.1"})

    # Credentials in the URL must never reach the browser.
    monkeypatch.setattr(settings, "pdns_auth_api_url", "http://user:secret@pdns.test:8081/")
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            return client.get("/api/server/status")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("is_admin", "pdns_status", "expected"),
    [
        (
            True,
            200,
            {
                "connected": True,
                "version": "5.0.1",
                "url": "http://pdns.test:8081/",
                "security": None,
            },
        ),
        (False, 200, {"connected": True, "version": "5.0.1", "url": None, "security": None}),
        (False, 503, {"connected": False, "version": None, "url": None, "security": None}),
    ],
)
def test_server_status(
    monkeypatch: pytest.MonkeyPatch,
    is_admin: bool,
    pdns_status: int,
    expected: dict[str, object],
) -> None:
    """The status tells whether PowerDNS answers; only admins get its URL, without credentials."""
    user = User(id=1, username="user", is_admin=is_admin)
    response = _get_status(monkeypatch, user, pdns_status)
    assert response.status_code == 200
    assert response.json() == expected


@pytest.mark.parametrize(
    ("is_admin", "expected"),
    [
        (
            True,
            {
                "level": "mandatory",
                "message": "Upgrade now, see https://doc.powerdns.com/authoritative/"
                "security-advisories/powerdns-advisory-2026-14.html",
                "url": "https://doc.powerdns.com/authoritative/"
                "security-advisories/powerdns-advisory-2026-14.html",
            },
        ),
        (False, None),
    ],
)
def test_server_status_security_advisory(
    monkeypatch: pytest.MonkeyPatch, is_admin: bool, expected: dict[str, str] | None
) -> None:
    """An upgrade asked by PowerDNS is reported, with its advisory, to admins only."""
    user = User(id=1, username="user", is_admin=is_admin)
    response = _get_status(monkeypatch, user, 200, security_status="3")
    assert response.json()["security"] == expected


def test_server_status_requires_authentication(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The status needs a session."""
    assert _get_status(monkeypatch, None, 200).status_code == 401


@pytest.mark.parametrize(
    ("is_admin", "expected"), [(True, ["a.test.", "b.test."]), (False, ["a.test."])]
)
def test_search_only_returns_the_zones_of_the_user_accounts(
    monkeypatch: pytest.MonkeyPatch, is_admin: bool, expected: list[str]
) -> None:
    """A non-admin only finds the zones of their accounts."""
    account = f"search-{secrets.token_hex(4)}"

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search-data"):
            return httpx.Response(
                200,
                json=[
                    {"name": f"www.{z}", "object_type": "record", "zone_id": z}
                    for z in ("a.test.", "b.test.")
                ],
            )
        zones = [("a.test.", account), ("b.test.", "other-account")]
        return httpx.Response(
            200,
            json=[{"id": z, "name": z, "kind": "Native", "account": a} for z, a in zones],
        )

    try:
        with TestClient(app) as client:
            user = add_member(client, account, ZoneRole.viewer)
            user.is_admin = is_admin
            app.dependency_overrides[get_current_user] = lambda: user
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            response = client.get("/api/search", params={"q": "www*"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert [r["zone_id"] for r in response.json()] == expected


def _call_as_member(
    monkeypatch: pytest.MonkeyPatch, role: ZoneRole | None, method: str, url: str
) -> tuple[httpx.Response, list[str]]:
    """Call a server route as a member of the account of the a.test. zone.

    ``role`` None makes the caller a super admin. Return the response and the
    paths of the requests that reached PowerDNS.
    """
    account = f"server-{secrets.token_hex(4)}"
    reached: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        reached.append(request.url.path)
        if request.url.path.endswith("/zones/a.test."):
            return httpx.Response(
                200, json={"id": "a.test.", "name": "a.test.", "account": account}
            )
        if request.url.path.endswith("/cache/flush"):
            return httpx.Response(200, json={"count": 1, "result": "Flushed cache."})
        return httpx.Response(200, json=[])

    try:
        with TestClient(app) as client:
            user = add_member(client, account, role or ZoneRole.viewer)
            user.is_admin = role is None
            app.dependency_overrides[get_current_user] = lambda: user
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            response = client.request(method, url)
    finally:
        app.dependency_overrides.clear()
    return response, reached


@pytest.mark.parametrize(
    ("role", "expected"),
    [(None, 200), (ZoneRole.admin, 200), (ZoneRole.manager, 403), (ZoneRole.viewer, 403)],
)
def test_cache_flush_needs_the_admin_role_on_the_zone(
    monkeypatch: pytest.MonkeyPatch, role: ZoneRole | None, expected: int
) -> None:
    """Only a super admin or an admin of the zone's account may flush its cache."""
    response, reached = _call_as_member(monkeypatch, role, "PUT", "/api/cache/flush?domain=a.test")
    assert response.status_code == expected
    assert any(p.endswith("/cache/flush") for p in reached) is (expected == 200)


@pytest.mark.parametrize(("role", "expected"), [(None, 200), (ZoneRole.admin, 403)])
def test_statistics_rings_are_for_super_admins(
    monkeypatch: pytest.MonkeyPatch, role: ZoneRole | None, expected: int
) -> None:
    """The rings (queried names, client addresses of every zone) need the super admin role."""
    response, reached = _call_as_member(
        monkeypatch, role, "GET", "/api/statistics?includerings=true"
    )
    assert response.status_code == expected
    assert bool(reached) is (expected == 200)
