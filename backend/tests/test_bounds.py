"""Tests of the size limits of the request bodies and parameters."""

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from app.dependencies import get_current_user
from app.main import app
from app.models.user import User
from app.schemas.acme import AcmeApiKeyZoneCreate
from app.schemas.admin import UserAccountAssign, ZoneRecordTypesUpdate
from app.schemas.audit import SmtpSettingsUpdate
from app.schemas.pdns import RRset, RRsetChange, ZoneCreate
from app.schemas.token import TokenCreate
from app.schemas.types import MAX_LIST, MAX_RECORDS, MAX_SMALL_LIST

_SMTP = {
    "enabled": False,
    "host": "smtp.example.test",
    "port": 587,
    "username": "",
    "password": "",
    "from_email": "",
    "recipient_email": "",
    "use_tls": False,
    "use_starttls": True,
}


@pytest.mark.parametrize(
    ("model", "valid", "too_big"),
    [
        (ZoneCreate, {"name": "a" * 255}, {"name": "a" * 256}),
        (
            ZoneCreate,
            {"name": "example.test.", "masters": ["192.0.2.1"] * MAX_SMALL_LIST},
            {"name": "example.test.", "masters": ["192.0.2.1"] * (MAX_SMALL_LIST + 1)},
        ),
        (
            RRsetChange,
            {
                "changetype": "REPLACE",
                "name": "a.test.",
                "type": "TXT",
                "records": [{"content": "x" * 65535}],
            },
            {
                "changetype": "REPLACE",
                "name": "a.test.",
                "type": "TXT",
                "records": [{"content": "x" * 65536}],
            },
        ),
        (
            RRsetChange,
            {
                "changetype": "REPLACE",
                "name": "a.test.",
                "type": "A",
                "records": [{"content": "192.0.2.1"}] * MAX_RECORDS,
            },
            {
                "changetype": "REPLACE",
                "name": "a.test.",
                "type": "A",
                "records": [{"content": "192.0.2.1"}] * (MAX_RECORDS + 1),
            },
        ),
        (
            RRsetChange,
            {"changetype": "DELETE", "name": "a.test.", "type": "A", "ttl": 0},
            {"changetype": "DELETE", "name": "a.test.", "type": "A", "ttl": -1},
        ),
        (UserAccountAssign, {"user_ids": [1] * MAX_LIST}, {"user_ids": [1] * (MAX_LIST + 1)}),
        (ZoneRecordTypesUpdate, {"types": ["A"] * MAX_SMALL_LIST}, {"types": ["A" * 21]}),
        (TokenCreate, {"name": "n" * 100}, {"name": "n" * 101}),
        (SmtpSettingsUpdate, {**_SMTP, "port": 65535}, {**_SMTP, "port": 65536}),
    ],
)
def test_request_schemas_are_bounded(
    model: type[BaseModel], valid: dict[str, object], too_big: dict[str, object]
) -> None:
    """A value at the limit is accepted, one past it is refused."""
    model.model_validate(valid)
    with pytest.raises(ValidationError):
        model.model_validate(too_big)


@pytest.mark.parametrize(
    ("model", "field"), [(TokenCreate, "token"), (AcmeApiKeyZoneCreate, "key")]
)
def test_a_secret_of_the_caller_is_refused(model: type[BaseModel], field: str) -> None:
    """Tokens and ACME keys are always generated: a chosen (maybe weak) secret is refused."""
    with pytest.raises(ValidationError):
        model.model_validate({"name": "ci", field: "weak"})


def test_rrsets_read_from_powerdns_keep_long_records() -> None:
    """The response schema accepts what PowerDNS stores (long TXT, comments)."""
    RRset.model_validate(
        {
            "name": "a.test.",
            "type": "TXT",
            "ttl": 3600,
            "records": [{"content": "x" * 60000}],
            "comments": [{"content": "c" * 60000, "account": "ops"}],
        }
    )


def test_login_refuses_an_oversized_body() -> None:
    """An oversized username is refused before any work."""
    with TestClient(app) as client:
        response = client.post("/api/auth/login", json={"username": "u" * 51, "password": "x"})
    assert response.status_code == 422


def test_search_term_is_bounded() -> None:
    """The global search refuses a term longer than a DNS name."""
    app.dependency_overrides[get_current_user] = lambda: User(id=1, username="u", is_admin=True)
    try:
        with TestClient(app) as client:
            response = client.get("/api/search", params={"q": "a" * 256})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422


@pytest.mark.parametrize("chunked", [False, True])
def test_a_body_over_the_limit_is_refused(chunked: bool) -> None:
    """An oversized body gets 413 before any route reads it, declared or streamed."""
    body = b"x" * (2 * 1024 * 1024 + 1)
    with TestClient(app) as client:
        content = iter([body[:10], body[10:]]) if chunked else body
        response = client.post("/api/auth/login", content=content)
        # Only the zone file import takes more: here, it goes on to the sign-in check.
        upload = client.post("/api/zones/a.test./import", files={"file": body})
    assert (response.status_code, upload.status_code) == (413, 401)
