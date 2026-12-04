"""Tests of the record type catalogue and of the types allowed on a zone."""

import secrets
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.dependencies import get_current_user
from app.main import app
from app.models.user import User
from app.services import record_type_service


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Return a started client; the dependency overrides are cleared afterwards."""
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login_as(is_admin: bool) -> None:
    """Make the requests come from a (super) admin or from a plain user."""
    user = User(id=999_999, username="tester", is_admin=is_admin)
    app.dependency_overrides[get_current_user] = lambda: user


def test_admin_manages_the_record_type_catalogue(client: TestClient) -> None:
    """A super admin creates, updates and deletes a record type."""
    _login_as(is_admin=True)
    name = f"T{secrets.token_hex(3).upper()}"

    created = client.post("/api/admin/record-types", json={"name": name.lower()})
    assert created.status_code == 201
    assert created.json()["name"] == name
    rt_id = created.json()["id"]

    duplicate = client.post("/api/admin/record-types", json={"name": name})
    assert duplicate.status_code == 409

    listed = client.get("/api/admin/record-types")
    assert name in [rt["name"] for rt in listed.json()]

    updated = client.patch(f"/api/admin/record-types/{rt_id}", json={"enabled": False})
    assert updated.status_code == 200
    assert updated.json()["enabled"] is False

    assert client.delete(f"/api/admin/record-types/{rt_id}").status_code == 204
    assert client.delete(f"/api/admin/record-types/{rt_id}").status_code == 404
    assert client.patch(f"/api/admin/record-types/{rt_id}", json={}).status_code == 404


def test_record_type_catalogue_is_admin_only(client: TestClient) -> None:
    """A user who is not a super admin may not change the catalogue."""
    _login_as(is_admin=False)
    assert client.get("/api/admin/record-types").status_code == 403
    assert client.post("/api/admin/record-types", json={"name": "ZZZ"}).status_code == 403


def test_record_type_catalogue_requires_authentication(client: TestClient) -> None:
    """Without a session, the catalogue is refused."""
    assert client.get("/api/admin/record-types").status_code == 401


def test_zone_record_types_fall_back_to_the_catalogue(client: TestClient) -> None:
    """A zone uses its own list when it has one, else the enabled catalogue types."""
    zone_id = f"zone-{secrets.token_hex(4)}.test."

    async def scenario() -> None:
        async with async_session() as db:
            enabled = [
                rt.name for rt in await record_type_service.list_record_types(db) if rt.enabled
            ]

            assert await record_type_service.get_zone_record_types(db, zone_id) == (enabled, False)

            types = await record_type_service.set_zone_record_types(db, zone_id, ["txt", "a"])
            assert types == (["A", "TXT"], True)
            assert await record_type_service.get_zone_record_types(db, zone_id) == (
                ["A", "TXT"],
                True,
            )

            reset = await record_type_service.set_zone_record_types(db, zone_id, [])
            assert reset == (enabled, False)

    client.portal.call(scenario)  # type: ignore[union-attr]
