"""Tests of the application settings."""

import stat
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

import app.config
from app.config import Settings, _resolve_secret_key, env_overrides


def test_secrets_are_hidden_from_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    """A secret never shows in the repr of the settings (logs, tracebacks)."""
    monkeypatch.setenv("SECRET_KEY", "signing-key-value")
    monkeypatch.setenv("PDNS_AUTH_API_KEY", "pdns-key-value")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "oidc-secret-value")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-password-value")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    text = repr(settings)
    for value in ("signing-key", "pdns-key", "oidc-secret", "smtp-password"):
        assert value not in text
    assert settings.pdns_auth_api_key.get_secret_value() == "pdns-key-value"


@pytest.mark.parametrize("value", [None, "  "])
def test_pdns_api_key_is_required(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    """No default secret: a missing or blank PowerDNS API key stops the startup."""
    if value is None:
        monkeypatch.delenv("PDNS_AUTH_API_KEY")
    else:
        monkeypatch.setenv("PDNS_AUTH_API_KEY", value)
    with pytest.raises(ValidationError, match="pdns_auth_api_key"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_database_defaults_to_sqlite_in_the_data_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Without DATABASE_URL, the SQLite database lives in DATA_DIR."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.data_dir == tmp_path
    assert settings.database_url == f"sqlite+aiosqlite:///{tmp_path}/database.db"
    assert settings.secret_key_file == tmp_path / ".secret_key"


def test_env_overrides_give_the_clear_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """The connector rows receive the clear value of an overridden secret."""
    monkeypatch.setenv("SMTP_PASSWORD", "relay-password")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setattr(app.config, "settings", Settings(_env_file=None))  # type: ignore[call-arg]

    overrides = env_overrides("smtp_")
    assert overrides["password"] == "relay-password"
    assert overrides["host"] == "smtp.example.test"
    assert not any(isinstance(value, SecretStr) for value in overrides.values())


def test_generated_secret_key_is_private_and_reused(tmp_path: Path) -> None:
    """Without SECRET_KEY, one key is generated, kept 0600, and read back."""
    key_file = tmp_path / ".secret_key"

    first = _resolve_secret_key("", key_file)
    assert len(first) >= 64
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    assert _resolve_secret_key("", key_file) == first
    assert _resolve_secret_key("explicit", key_file) == "explicit"
