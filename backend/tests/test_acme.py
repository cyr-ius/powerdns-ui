"""Tests of the PowerDNS compatibility API used by the ACME clients."""

import json
import secrets
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.database import async_session
from app.main import app
from app.services import acme_service, auth_service, pdns_service

_RECORD = {"name": "_acme-challenge.acme.test", "type": "TXT"}


@pytest.mark.parametrize(
    ("server", "body", "status_code"),
    [
        # As LEGO sends it: no final dot, extra fields, null records on a deletion.
        (
            "localhost",
            {
                "kind": "Native",
                "rrsets": [
                    {
                        **_RECORD,
                        "kind": "Master",
                        "ttl": 60,
                        "records": [{"content": '"x"', "name": "n", "type": "TXT", "ttl": 60}],
                    },
                    {**_RECORD, "changetype": "delete", "records": None},
                ],
            },
            204,
        ),
        ("localhost%3Fx", {"rrsets": []}, 422),  # would reach another path of the PowerDNS API
        ("localhost", [], 422),
        ("localhost", {"rrsets": ["x"]}, 422),
        ("localhost", {"rrsets": [{**_RECORD, "records": [{"content": {"a": 1}}]}]}, 422),
        ("localhost", {"rrsets": [{**_RECORD, "type": "A"}]}, 403),
        ("localhost", {"rrsets": [{"name": "www.acme.test", "type": "TXT"}]}, 403),
    ],
)
def test_acme_patch_is_validated(
    monkeypatch: pytest.MonkeyPatch, server: str, body: Any, status_code: int
) -> None:
    """Only a well-formed change of the challenges reaches PowerDNS."""
    sent: list[tuple[str, Any]] = []

    def pdns(request: httpx.Request) -> httpx.Response:
        sent.append((request.url.path, json.loads(request.content)))
        return httpx.Response(204)

    async def create_key() -> str:
        async with async_session() as db:
            user = await auth_service.create_user(db, f"acme-{secrets.token_hex(4)}")
            _, raw = await acme_service.create_zone_key(db, "acme.test.", user.id, "k")  # type: ignore[arg-type]
            return raw

    with TestClient(app, raise_server_exceptions=False) as client:
        raw = client.portal.call(create_key)  # type: ignore[union-attr]
        transport = httpx.MockTransport(pdns)
        mock = httpx.AsyncClient(base_url="http://pdns.test", transport=transport)
        monkeypatch.setattr(pdns_service, "_client", mock)
        # Some clients (acme.sh) do not declare the body as JSON.
        response = client.patch(
            f"/api/v1/servers/{server}/zones/acme.test.",
            content=json.dumps(body),
            headers={"X-API-Key": raw, "Content-Type": "application/x-www-form-urlencoded"},
        )

    assert response.status_code == status_code
    if status_code != 204:
        assert sent == []
        return
    name = "_acme-challenge.acme.test."
    replaced = {"name": name, "type": "TXT", "changetype": "REPLACE", "ttl": 60}
    replaced["records"] = [{"content": '"x"', "disabled": False}]
    deleted = {"name": name, "type": "TXT", "changetype": "DELETE"}
    assert sent == [("/api/v1/servers/localhost/zones/acme.test.", {"rrsets": [replaced, deleted]})]
