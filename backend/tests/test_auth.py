"""Tests of the local login and of the OIDC provider calls."""

import asyncio
import secrets
import threading
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import async_session
from app.exceptions import OidcAccountConflictError, OidcError
from app.main import _initialize, app
from app.models.user import User
from app.routers import auth
from app.services import admin_service, audit_service, auth_service, token_service


def test_login_with_a_too_long_password_is_refused() -> None:
    """A password longer than bcrypt's 72 bytes fails the login, not the server."""
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "a" * 100})
    assert response.status_code == 401


def test_verify_password_refuses_more_than_72_bytes() -> None:
    """The 73rd byte would otherwise make bcrypt raise ValueError."""
    hashed = auth_service.hash_password("Correct-Horse9")
    assert auth_service.verify_password("Correct-Horse9", hashed) is True
    assert auth_service.verify_password("x" * 73, hashed) is False


def test_theme_is_remembered_per_user() -> None:
    """The theme chosen by a user is kept on the server and returned by /me."""
    username, password = f"theme-{secrets.token_hex(4)}", "Correct-Horse9"

    async def create() -> None:
        async with async_session() as db:
            await auth_service.create_user(db, username, password)

    with TestClient(app) as client:
        client.portal.call(create)  # type: ignore[union-attr]
        client.post("/api/auth/login", json={"username": username, "password": password})
        assert client.get("/api/auth/me").json()["theme"] == "auto"
        assert client.put("/api/auth/me/theme", json={"theme": "dark"}).status_code == 204
        assert client.put("/api/auth/me/theme", json={"theme": "pink"}).status_code == 422
        assert client.get("/api/auth/me").json()["theme"] == "dark"


@pytest.mark.parametrize(
    "configured",
    [
        "https://idp.example.test/realms/ops",
        "https://idp.example.test/realms/ops/",
        "https://idp.example.test/realms/ops/.well-known/openid-configuration",
    ],
)
def test_oidc_issuer_or_discovery_url(configured: str) -> None:
    """OIDC_ISSUER takes an issuer; the former full discovery URL still works."""
    assert auth_service.discovery_document_url(configured) == (
        "https://idp.example.test/realms/ops/.well-known/openid-configuration"
    )


def test_oidc_discovery_cache_follows_a_new_issuer(monkeypatch: pytest.MonkeyPatch) -> None:
    """A worker that did not clear its cache still asks a new issuer for its document.

    With several workers, only the one handling a change of the OIDC settings
    clears its cache: the others must not keep using the former provider.
    """
    asked: list[str] = []

    def provider(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        return httpx.Response(200, json={"issuer": f"https://{request.url.host}"})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        auth_service.httpx,
        "AsyncClient",
        lambda **kwargs: real_client(transport=httpx.MockTransport(provider), **kwargs),
    )
    auth_service.clear_oidc_cache()

    async def discover(issuer: str) -> str:
        document = await auth_service._get_oidc_discovery({"discovery_url": issuer})
        return str(document["issuer"])

    async def scenario() -> list[str]:
        return [
            await discover("https://old.test"),
            await discover("https://old.test"),
            await discover("https://new.test"),
        ]

    try:
        assert asyncio.run(scenario()) == [
            "https://old.test",
            "https://old.test",
            "https://new.test",
        ]
        assert asked == ["old.test", "new.test"]
    finally:
        auth_service.clear_oidc_cache()


@pytest.mark.parametrize("disabled", [True, False])
def test_a_login_tells_nothing_about_the_account(
    monkeypatch: pytest.MonkeyPatch, disabled: bool
) -> None:
    """A disabled account and an unknown one get the same answer, for the same work."""
    username, password = f"gone-{secrets.token_hex(4)}", "Correct-Horse9"
    checked: list[bytes] = []
    real_check = auth_service.bcrypt.checkpw

    def checkpw(plain: bytes, hashed: bytes) -> bool:
        checked.append(hashed)
        return real_check(plain, hashed)

    async def scenario() -> None:
        async with async_session() as db:
            user = await auth_service.create_user(db, username, password)
            await admin_service.update_user(db, user, {"is_active": False})

    async def outcomes() -> list[str]:
        async with async_session() as db:
            return [e.status for e in await audit_service.list_audit_logs(db, username=username)]

    monkeypatch.setattr(auth_service.bcrypt, "checkpw", checkpw)
    with TestClient(app) as client:
        if disabled:
            client.portal.call(scenario)  # type: ignore[union-attr]
        response = client.post("/api/auth/login", json={"username": username, "password": password})
        assert client.portal.call(outcomes) == ["failure"]  # type: ignore[union-attr]
    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect credentials"}
    assert "set-cookie" not in response.headers
    assert len(checked) == 1


def test_a_disabled_sso_account_gets_no_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider accepts the user, but the account is disabled here."""

    def returns(value: Any) -> Any:
        async def call(*_args: Any, **_kwargs: Any) -> Any:
            return value

        return call

    user = User(id=1, username=f"sso-{secrets.token_hex(4)}", is_oidc=True, is_active=False)
    claims = {"iss": "https://idp.test", "sub": "1"}
    monkeypatch.setattr(auth, "_get_oidc_cfg", returns({"client_id": "x"}))
    monkeypatch.setattr(auth_service, "validate_oidc_flow", lambda *_: ("nonce", "verifier"))
    tokens = {"id_token": "t", "access_token": "a"}
    monkeypatch.setattr(auth_service, "exchange_oidc_code", returns(tokens))
    monkeypatch.setattr(auth_service, "verify_oidc_id_token", returns(claims))
    monkeypatch.setattr(auth_service, "get_oidc_userinfo", returns(claims))
    monkeypatch.setattr(auth_service, "get_or_create_oidc_user", returns(user))
    with TestClient(app) as client:
        response = client.get("/api/auth/oidc/callback?code=c&state=s", follow_redirects=False)
    assert response.headers["location"] == "/login?error=oidc_failed"
    assert f"{settings.auth_cookie_name}=" not in str(response.headers.get_list("set-cookie"))


def test_login_attempts_are_limited_per_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """Changing address or the case of the name gives no more attempts on an account."""
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login_account_max_attempts", 2)
    # Windows follow the clock: a long one cannot end in the middle of the test.
    monkeypatch.setattr(settings, "rate_limit_login_window_seconds", 10**9)
    name = f"Target-{secrets.token_hex(4)}"
    with TestClient(app) as client:
        responses = [
            client.post("/api/auth/login", json={"username": username, "password": "x"})
            for username in (name, name.lower(), name.upper(), f"other-{name}")
        ]
    assert [r.status_code for r in responses] == [401, 401, 429, 401]
    assert int(responses[2].headers["retry-after"]) > 0


def test_password_changes_are_limited_and_leave_the_event_loop_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stolen session cannot search the password, and bcrypt never blocks the other requests."""
    username, password = f"change-{secrets.token_hex(4)}", "Correct-Horse9"
    threads: set[int] = set()

    def traced(function: Any) -> Any:
        def call(*args: bytes) -> Any:
            threads.add(threading.get_ident())
            return function(*args)

        return call

    async def create() -> int:
        async with async_session() as db:
            await auth_service.create_user(db, username, password)
        return threading.get_ident()

    for name in ("checkpw", "hashpw"):
        monkeypatch.setattr(auth_service.bcrypt, name, traced(getattr(auth_service.bcrypt, name)))
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login_account_max_attempts", 2)
    monkeypatch.setattr(settings, "rate_limit_login_window_seconds", 10**9)
    with TestClient(app) as client:
        loop_thread = client.portal.call(create)  # type: ignore[union-attr]
        client.post("/api/auth/login", json={"username": username, "password": password})
        statuses = [
            client.put(
                "/api/auth/change-password",
                json={"current_password": current, "new_password": "Other-Horse9"},
            ).status_code
            for current in ("wrong", password, "Other-Horse9")
        ]
    assert statuses == [401, 204, 429]
    assert threads
    assert loop_thread not in threads


def test_an_access_token_cannot_create_another_one() -> None:
    """A stolen token would otherwise outlive its expiry and its revocation."""
    username, password = f"pat-{secrets.token_hex(4)}", "Correct-Horse9"

    async def create() -> str:
        async with async_session() as db:
            user = await auth_service.create_user(db, username, password)
            _, raw = await token_service.create_token(db, user.id, "ci", None, 7)  # type: ignore[arg-type]
            return raw

    async def outcomes() -> list[str]:
        async with async_session() as db:
            logs = await audit_service.list_audit_logs(db, username=username, resource_type="token")
            return [entry.status for entry in logs]

    with TestClient(app) as client:
        raw = client.portal.call(create)  # type: ignore[union-attr]
        bearer = {"Authorization": f"Bearer {raw}"}
        assert client.get("/api/tokens", headers=bearer).status_code == 200
        refused = client.post("/api/tokens", json={"name": "forever"}, headers=bearer)
        assert refused.status_code == 403
        assert client.portal.call(outcomes) == ["failure"]  # type: ignore[union-attr]

        client.post("/api/auth/login", json={"username": username, "password": password})
        assert client.post("/api/tokens", json={"name": "mine"}).status_code == 201


def test_an_sso_user_never_becomes_the_initial_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider may let its users choose their name, ADMIN_USERNAME included."""
    name = f"sso-{secrets.token_hex(4)}"

    async def scenario() -> bool:
        async with async_session() as db:
            user = await auth_service.get_or_create_oidc_user(db, "https://idp.test", "1", name, "")
            monkeypatch.setattr(settings, "admin_username", name)
            await _initialize()
            await db.refresh(user)
            monkeypatch.setattr(settings, "admin_username", f"{name}-new")
            with pytest.raises(OidcAccountConflictError):
                await auth_service.get_or_create_oidc_user(
                    db, "https://idp.test", "2", f"{name}-new", ""
                )
            return user.is_admin

    with TestClient(app) as client:
        assert client.portal.call(scenario) is False  # type: ignore[union-attr]


@pytest.mark.parametrize(("must_change", "kept"), [(True, False), (False, False), (None, True)])
def test_a_password_reset_revokes_the_access_tokens(must_change: bool | None, kept: bool) -> None:
    """A reset by an administrator cuts every access; a user changing theirs keeps the tokens."""
    username, password = f"pat-{secrets.token_hex(4)}", "Correct-Horse9"

    async def create() -> str:
        async with async_session() as db:
            user = await auth_service.create_user(db, username, password)
            _, raw = await token_service.create_token(db, user.id, "t")  # type: ignore[arg-type]
            return raw

    async def reset() -> None:
        async with async_session() as db:
            user = await auth_service.get_user_by_username(db, username)
            assert user is not None
            await admin_service.reset_password(db, user, password, must_change=bool(must_change))

    async def valid(raw: str) -> bool:
        async with async_session() as db:
            return await token_service.verify_token(db, raw) is not None

    with TestClient(app) as client:
        raw = client.portal.call(create)  # type: ignore[union-attr]
        if must_change is None:
            client.post("/api/auth/login", json={"username": username, "password": password})
            body = {"current_password": password, "new_password": "Correct-Horse10"}
            assert client.put("/api/auth/change-password", json=body).status_code == 204
        else:
            client.portal.call(reset)  # type: ignore[union-attr]
        assert client.portal.call(valid, raw) is kept  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("advertised", "accepted"),
    [
        ("https://idp.test/realms/ops", True),
        ("https://idp.test/realms/ops/", True),  # some providers add the final slash
        ("https://idp.test/realms/other", False),
        (None, False),
    ],
)
def test_oidc_discovery_must_advertise_the_configured_issuer(
    monkeypatch: pytest.MonkeyPatch, advertised: str | None, accepted: bool
) -> None:
    """A discovery document naming another issuer would widen the tokens accepted."""

    async def document(_method: str, _url: str) -> dict[str, Any]:
        return {"issuer": advertised}

    monkeypatch.setattr(auth_service, "_oidc_json", document)
    auth_service.clear_oidc_cache()
    url = "https://idp.test/realms/ops/.well-known/openid-configuration"
    call = auth_service._get_oidc_discovery({"discovery_url": url})
    try:
        if accepted:
            assert asyncio.run(call) == {"issuer": advertised}
        else:
            with pytest.raises(OidcError):
                asyncio.run(call)
    finally:
        auth_service.clear_oidc_cache()
