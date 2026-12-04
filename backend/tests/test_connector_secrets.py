"""The OIDC client secret and the SMTP password never go back to the browser."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_current_user
from app.main import app
from app.models.smtp_settings import SmtpSettings
from app.models.user import User
from app.services import audit_service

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
        from app.database import async_session
        from app.services import admin_service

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
