"""Tests of the zone routes."""

import secrets
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.dependencies import get_current_user
from app.exceptions import InvalidInputError
from app.main import app
from app.models.account import ZoneRole
from app.models.user import User
from app.routers.zones import operations
from app.services import acme_service, audit_service, pdns_service, record_type_service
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


@pytest.mark.parametrize(
    ("content", "status_code"),
    [
        (b"x" * 81, 413),  # refused before parsing
        # A few bytes that would write any number of records.
        (b"$TTL 60\n$GENERATE 1-3 h$ A 192.0.2.$\n", 422),
    ],
)
def test_import_refuses_a_file_too_large_or_that_expands(
    monkeypatch: pytest.MonkeyPatch, content: bytes, status_code: int
) -> None:
    """A zone file over the size limit, or with $GENERATE, is refused without any write."""
    calls: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        return httpx.Response(200, json={"name": "example.org.", "rrsets": []})

    monkeypatch.setattr(operations, "MAX_ZONE_FILE_SIZE", 80)
    admin = User(id=1, username="root", is_admin=True)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            files = {"file": ("example.org.zone", content, "text/plain")}
            response = client.post("/api/zones/example.org./import", files=files)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status_code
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
        # PowerDNS decodes the escapes ("\\116" is "t"): the check would miss the parent.
        ("www.vic\\116im.test.", "other-account", 422),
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


@pytest.mark.parametrize("zone_id", ["own.test.", "own.test", "OWN.test."])
def test_zone_record_types_hold_for_every_spelling_and_for_the_import(
    monkeypatch: pytest.MonkeyPatch, zone_id: str
) -> None:
    """The list of a zone applies however its id is written, and to an imported file."""
    account = f"own-{secrets.token_hex(4)}"
    writes: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            writes.append(request.method)
            return httpx.Response(204)
        # PowerDNS finds the zone whatever the spelling, and answers its canonical id.
        zone = {"id": "own.test.", "name": "own.test.", "kind": "Native", "account": account}
        return httpx.Response(200, json=zone | {"rrsets": []})

    async def restrict() -> None:
        async with async_session() as db:
            await record_type_service.set_zone_record_types(db, "own.test.", ["A"])

    change = {"changetype": "REPLACE", "name": "x.own.test.", "ttl": 60}
    txt = change | {"type": "TXT", "records": [{"content": '"x"'}]}
    base = f"/api/zones/{zone_id}"
    try:
        with TestClient(app) as client:
            admin = add_member(client, account, ZoneRole.admin)
            client.portal.call(restrict)  # type: ignore[union-attr]
            app.dependency_overrides[get_current_user] = lambda: admin
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            patched = client.patch(f"{base}/rrsets", json={"rrsets": [txt]})
            refused = client.post(
                f"{base}/import", files={"file": ("z", b'$TTL 60\nx IN TXT "x"\n')}
            )
            assert (patched.status_code, refused.status_code, writes) == (403, 403, [])

            # SOA and NS are skipped by the import: they do not make it fail.
            allowed = client.post(
                f"{base}/import",
                files={"file": ("z", b"$TTL 60\n@ IN NS ns.own.test.\nx IN A 192.0.2.1\n")},
            )
            assert (allowed.status_code, writes) == (204, ["PATCH"])
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("method", "path", "status_code", "events_left"),
    [
        ("POST", "/api/zones", 409, ["failure"]),
        # Read as the parent of the metadata: it would delete the whole zone.
        ("DELETE", "/api/zones/own.test./metadata/%2E%2E", 422, ["failure"]),
        ("PUT", "/api/zones/own.test./metadata/x%3Fy", 422, ["failure"]),
        ("DELETE", "/api/views/%2E%2E/zones", 422, []),
    ],
)
def test_a_refused_write_is_a_client_error(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    status_code: int,
    events_left: list[str],
) -> None:
    """Neither an error of PowerDNS nor a value that changes the API path gives a 500."""
    writes: list[str] = []
    events: list[tuple[str, str]] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            zone = {"id": "own.test.", "name": "own.test.", "kind": "Native", "account": ""}
            return httpx.Response(200, json=zone)
        writes.append(f"{request.method} {request.url.path}")
        return httpx.Response(409, json={"error": "Domain already exists"})

    async def log_action(_db: object, **entry: Any) -> None:
        events.append((entry["action"], entry["status"]))

    monkeypatch.setattr(audit_service, "log_action", log_action)
    admin = User(id=1, username="root", is_admin=True)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            body = {"name": "own.test.", "kind": "x"} if method != "DELETE" else None
            response = client.request(method, path, json=body)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == status_code
    assert bool(writes) == (status_code == 409)
    assert [status for _, status in events] == events_left


def test_lua_records_are_reserved_to_super_admins(monkeypatch: pytest.MonkeyPatch) -> None:
    """Their code runs in PowerDNS: no list of types opens them to another user."""
    account = f"lua-{secrets.token_hex(4)}"
    zone_id = f"{account}.test."
    writes: list[str] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method != "GET":
            writes.append(request.method)
            return httpx.Response(204)
        zone = {"id": zone_id, "name": zone_id, "kind": "Native", "account": account}
        return httpx.Response(200, json=zone | {"rrsets": []})

    # PowerDNS reads the number of a type modulo 65536, and ignores what follows it.
    spellings = ["LUA", "lua", "TYPE65402", "type65402", "TYPE130938", "TYPE65402x"]

    async def allow_lua() -> None:
        async with async_session() as db:
            await record_type_service.set_zone_record_types(db, zone_id, ["A", *spellings[::2]])

    def write(record_type: str) -> int:
        change = {"changetype": "REPLACE", "name": f"x.{zone_id}", "ttl": 60, "type": record_type}
        rrsets = [change | {"records": [{"content": 'A "os.time()"'}]}]
        return client.patch(f"/api/zones/{zone_id}/rrsets", json={"rrsets": rrsets}).status_code

    types_url = f"/api/zones/{zone_id}/record-types"
    try:
        with TestClient(app) as client:
            admin = add_member(client, account, ZoneRole.admin)
            client.portal.call(allow_lua)  # type: ignore[union-attr]
            app.dependency_overrides[get_current_user] = lambda: admin
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            assert [write(name) for name in spellings] == [403] * len(spellings)
            zone_file = b"$TTL 60\nx IN TYPE65402 \\# 1 00\n"
            imported = client.post(f"/api/zones/{zone_id}/import", files={"file": ("z", zone_file)})
            assert (imported.status_code, writes) == (403, [])
            added = [client.put(types_url, json={"types": ["A", t]}) for t in spellings]
            assert [r.status_code for r in added] == [403] * len(spellings)

            # The types they may not write are not offered, and saving the list keeps them.
            assert client.get(types_url).json()["types"] == ["A"]
            saved = client.put(types_url, json={"types": ["A", "TXT"]})
            assert saved.json() == {"types": ["A", "TXT"], "is_custom": True}
            admin.is_admin = True
            assert "LUA" in client.get(types_url).json()["types"]
            assert (write("LUA"), writes) == (204, ["PATCH"])
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("path", "step"),
    [
        ("/api/zones", "delete"),
        ("/api/zones", "create"),
        ("/api/zones", "transfer"),
        ("/api/catalogues", "delete"),
        ("/api/catalogues", "create"),
    ],
)
def test_acme_keys_do_not_outlive_their_zone(
    monkeypatch: pytest.MonkeyPatch, path: str, step: str
) -> None:
    """Deleting a zone or giving it to another account revokes its ACME keys.

    So does creating it, since it may have been deleted outside the application.
    """
    account = f"acme-{secrets.token_hex(4)}"
    zone_name = f"{account}.test."

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/zones"):
            return httpx.Response(200, json=[])
        zone = {"id": zone_name, "name": zone_name, "kind": "Producer", "account": account}
        return httpx.Response(200, json=zone)

    async def create_keys(user_id: int) -> list[str]:
        async with async_session() as db:
            _, own = await acme_service.create_zone_key(db, zone_name, user_id, "own")
            # Keys of older releases carry a list of zones instead of a zone name.
            legacy, shared = await acme_service.create_zone_key(db, zone_name, user_id, "old")
            legacy.zone_name = None
            legacy.zones = f'["{zone_name.rstrip(".")}", "kept.test."]'
            db.add(legacy)
            _, other = await acme_service.create_zone_key(db, f"x{zone_name}", user_id, "other")
            await db.commit()
            return [own, shared, other]

    async def zones_of(raw_keys: list[str]) -> list[list[str] | None]:
        async with async_session() as db:
            keys = [await acme_service.verify_key(db, raw) for raw in raw_keys]
            return [acme_service.key_to_response(k)["zones"] if k else None for k in keys]

    try:
        with TestClient(app) as client:
            admin = add_member(client, account, ZoneRole.admin)
            raw_keys = client.portal.call(create_keys, admin.id)  # type: ignore[union-attr]
            app.dependency_overrides[get_current_user] = lambda: admin
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            if step == "delete":
                response = client.delete(f"{path}/{zone_name}")
            elif step == "transfer":
                admin.is_admin = True
                zone = {"name": zone_name, "kind": "Native", "account": account}
                assert client.put(f"{path}/{zone_name}", json=zone).is_success
                # Saving the zone under the same account keeps its keys.
                kept = client.portal.call(zones_of, raw_keys)  # type: ignore[union-attr]
                assert kept[0] == [zone_name]
                response = client.put(f"{path}/{zone_name}", json={**zone, "account": "other"})
            else:
                response = client.post(path, json={"name": zone_name, "account": account})
            assert response.is_success
            remaining = client.portal.call(zones_of, raw_keys)  # type: ignore[union-attr]
    finally:
        app.dependency_overrides.clear()

    assert remaining == [None, ["kept.test."], [f"x{zone_name}"]]


@pytest.mark.parametrize(
    ("method", "path", "body", "event"),
    [
        ("POST", "metadata", {"kind": "ALLOW-AXFR-FROM"}, ("create", "metadata")),
        ("PUT", "metadata/ALSO-NOTIFY", {"kind": "ALSO-NOTIFY"}, ("update", "metadata")),
        ("DELETE", "metadata/ALSO-NOTIFY", None, ("delete", "metadata")),
        ("POST", "cryptokeys", {"keytype": "ksk", "content": "PRIVATE"}, ("create", "cryptokey")),
        ("PUT", "cryptokeys/1", {"active": False}, ("update", "cryptokey")),
        ("DELETE", "cryptokeys/1", None, ("delete", "cryptokey")),
        ("PUT", "notify", None, ("notify", "zone")),
        ("PUT", "axfr-retrieve", None, ("axfr_retrieve", "zone")),
        ("PUT", "rectify", None, ("rectify", "zone")),
        ("PUT", "record-types", {"types": ["A"]}, ("update", "zone_record_types")),
        ("PATCH", "rrsets", {"rrsets": []}, ("update_records", "zone")),
        ("DELETE", "", None, ("delete", "zone")),
    ],
)
def test_sensitive_zone_changes_are_audited(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    event: tuple[str, str],
) -> None:
    """Each change leaves an event, done, refused by the role or failed in PowerDNS."""
    zone = {"id": "log.test.", "name": "log.test.", "kind": "Master", "account": "log-acc"}
    failing = False
    events: list[dict[str, Any]] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=zone)
        if failing:
            return httpx.Response(422, json={"error": "No"})
        key = {"id": 1, "keytype": "ksk", "active": True, "published": True}
        return httpx.Response(200, json={"kind": "ALSO-NOTIFY", "metadata": [], **key})

    async def log_action(_db: object, **entry: Any) -> None:
        events.append(entry)

    monkeypatch.setattr(audit_service, "log_action", log_action)
    try:
        with TestClient(app) as client:
            users = {r: add_member(client, "log-acc", r) for r in (ZoneRole.admin, ZoneRole.viewer)}
            monkeypatch.setattr(
                pdns_service,
                "_client",
                httpx.AsyncClient(base_url="http://pdns.test", transport=httpx.MockTransport(pdns)),
            )
            app.dependency_overrides[get_current_user] = lambda: users[role]
            for role, failing in (  # noqa: B007 - read by the functions above
                (ZoneRole.admin, False),
                (ZoneRole.viewer, False),
                (ZoneRole.admin, True),
            ):
                client.request(method, f"/api/zones/log.test./{path}".rstrip("/"), json=body)
    finally:
        app.dependency_overrides.clear()

    # The record types are kept by the application: PowerDNS cannot refuse them.
    last = "success" if path == "record-types" else "failure"
    assert [(e["action"], e["resource_type"], e["status"]) for e in events] == [
        (*event, "success"),
        (*event, "failure"),
        (*event, last),
    ]
    assert "PRIVATE" not in str(events)
