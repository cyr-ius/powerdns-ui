"""The OIDC client secret and the SMTP password never go back to the browser."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from app.config import Settings, settings
from app.database import async_session, init_db
from app.dependencies import get_current_user
from app.main import app
from app.models.smtp_settings import SmtpSettings
from app.models.user import User
from app.services import admin_service, audit_service

_OIDC = {
    "enabled": False,
    "client_id": "powerdns-ui",
    "client_secret": "oidc-client-secret",
    "discovery_url": "https://idp.example.test/.well-known/openid-configuration",
    "redirect_uri": "https://dns.example.test/api/auth/oidc/callback",
    "scopes": "openid email profile",
    "local_login_disabled": False,
    "post_logout_redirect_uri": "",
}
_SMTP = {
    "enabled": False,
    "host": "smtp.example.test",
    "port": 587,
    "username": "relay",
    "password": "smtp-relay-password",
    "from_email": "dns@example.test",
    "recipient_email": "ops@example.test",
    "use_tls": False,
    "use_starttls": True,
}


@pytest.fixture
def admin_client() -> Iterator[TestClient]:
    """Return a client whose requests come from a super admin."""
    app.dependency_overrides[get_current_user] = lambda: User(
        id=999_998, username="root", is_admin=True
    )
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def test_oidc_client_secret_is_write_only(admin_client: TestClient) -> None:
    """The secret is stored but never returned; an empty one keeps it."""
    saved = admin_client.put("/api/admin/oidc", json=_OIDC)
    assert saved.status_code == 200
    assert "oidc-client-secret" not in saved.text
    assert saved.json()["client_secret"] == ""
    assert saved.json()["client_secret_set"] is True

    read = admin_client.get("/api/admin/oidc")
    assert "oidc-client-secret" not in read.text
    assert read.json()["client_secret_set"] is True

    # Saving the form again without retyping the secret keeps it.
    kept = admin_client.put(
        "/api/admin/oidc", json={**_OIDC, "client_secret": "", "scopes": "openid"}
    )
    assert kept.json()["client_secret_set"] is True
    assert kept.json()["scopes"] == "openid"

    async def stored_secret() -> str:
        async with async_session() as db:
            cfg = await admin_service.get_oidc_settings(db)
            assert cfg is not None
            return cfg.client_secret

    assert admin_client.portal.call(stored_secret) == "oidc-client-secret"  # type: ignore[union-attr]


def test_smtp_password_is_write_only(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The password is never returned, and the test e-mail reuses the stored one."""
    saved = admin_client.put("/api/admin/audit/smtp", json=_SMTP)
    assert saved.status_code == 200
    assert "smtp-relay-password" not in saved.text
    assert saved.json()["password"] == ""
    assert saved.json()["password_set"] is True

    read = admin_client.get("/api/admin/audit/smtp")
    assert "smtp-relay-password" not in read.text
    assert read.json()["password_set"] is True

    kept = admin_client.put("/api/admin/audit/smtp", json={**_SMTP, "password": ""})
    assert kept.json()["password_set"] is True

    sent: list[SmtpSettings] = []
    monkeypatch.setattr(audit_service, "send_test_email", sent.append)
    probe = admin_client.post("/api/admin/audit/smtp/test", json={**_SMTP, "password": ""})
    assert probe.status_code == 200
    assert sent[0].password == "smtp-relay-password"

    # A password typed in the form is the one tested.
    admin_client.post("/api/admin/audit/smtp/test", json={**_SMTP, "password": "typed"})
    assert sent[1].password == "typed"


def test_stored_oidc_secret_is_not_reused_for_another_provider(admin_client: TestClient) -> None:
    """Pointing the settings to another provider requires the secret again."""
    admin_client.put("/api/admin/oidc", json=_OIDC)
    elsewhere = {**_OIDC, "client_secret": "", "discovery_url": "https://evil.test/.well-known"}

    refused = admin_client.put("/api/admin/oidc", json=elsewhere)
    assert refused.status_code == 422
    other_client = admin_client.put(
        "/api/admin/oidc", json={**_OIDC, "client_secret": "", "client_id": "other"}
    )
    assert other_client.status_code == 422
    assert admin_client.get("/api/admin/oidc").json()["discovery_url"] == _OIDC["discovery_url"]

    retyped = admin_client.put("/api/admin/oidc", json={**elsewhere, "client_secret": "new"})
    assert retyped.status_code == 200
    admin_client.put("/api/admin/oidc", json=_OIDC)


def test_stored_smtp_password_is_not_sent_to_another_server(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Changing the relay or the user name requires the password again."""
    admin_client.put("/api/admin/audit/smtp", json=_SMTP)
    sent: list[SmtpSettings] = []
    monkeypatch.setattr(audit_service, "send_test_email", sent.append)

    for change in ({"host": "smtp.evil.test"}, {"port": 2525}, {"username": "other"}):
        probe = admin_client.post(
            "/api/admin/audit/smtp/test", json={**_SMTP, "password": "", **change}
        )
        assert probe.status_code == 422, change
        saved = admin_client.put("/api/admin/audit/smtp", json={**_SMTP, "password": "", **change})
        assert saved.status_code == 422, change
    assert sent == []

    retyped = admin_client.post(
        "/api/admin/audit/smtp/test",
        json={**_SMTP, "password": "typed", "host": "smtp.other.test"},
    )
    assert retyped.status_code == 200
    assert sent[0].password == "typed"


async def _raw_secrets() -> list[str]:
    """Return both secrets as they are in the database."""
    async with async_session() as db:
        connection = await db.connection()
        return [
            (await connection.execute(text(f"SELECT {column} FROM {table}"))).scalar_one()
            for table, column in (("oidcsettings", "client_secret"), ("smtpsettings", "password"))
        ]


async def _store_in_clear() -> None:
    """Write both secrets as an older version did."""
    async with async_session() as db:
        connection = await db.connection()
        await connection.execute(text("UPDATE oidcsettings SET client_secret = 'old-oidc'"))
        await connection.execute(text("UPDATE smtpsettings SET password = 'old-smtp'"))
        await db.commit()


async def _secrets() -> list[str]:
    """Return both secrets as the application reads them."""
    async with async_session() as db:
        oidc = await admin_service.get_oidc_settings(db)
        smtp = await audit_service.get_smtp_settings(db)
        assert oidc is not None and smtp is not None
        return [oidc.client_secret, smtp.password]


def test_secrets_are_encrypted_in_the_database(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A copy of the database gives no secret, and another signing key reads none."""
    call = admin_client.portal.call  # type: ignore[union-attr]
    admin_client.put("/api/admin/oidc", json=_OIDC)
    admin_client.put("/api/admin/audit/smtp", json=_SMTP)
    assert all(raw.startswith("enc:v1:") for raw in call(_raw_secrets))
    assert call(_secrets) == [_OIDC["client_secret"], _SMTP["password"]]

    monkeypatch.setattr(settings, "secret_key", SecretStr("another-key" * 4))
    assert call(_secrets) == ["", ""]
    assert admin_client.get("/api/admin/oidc").json()["client_secret_set"] is False


@pytest.mark.parametrize("durable", [True, False])
def test_secrets_in_clear_are_encrypted_at_startup(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch, durable: bool
) -> None:
    """Unless the signing key dies with the process: the secrets would be lost."""
    call = admin_client.portal.call  # type: ignore[union-attr]
    admin_client.put("/api/admin/oidc", json=_OIDC)
    admin_client.put("/api/admin/audit/smtp", json=_SMTP)
    call(_store_in_clear)
    monkeypatch.setattr(Settings, "secret_key_is_durable", property(lambda _: durable))
    call(init_db)
    assert [raw.startswith("enc:v1:") for raw in call(_raw_secrets)] == [durable, durable]
    assert call(_secrets) == ["old-oidc", "old-smtp"]
