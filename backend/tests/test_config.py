"""Tests of the application settings."""

import os
import stat
import subprocess
import sys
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
    assert settings.key_file == tmp_path / ".secret_key"


@pytest.mark.parametrize(
    ("variable", "field", "value", "expected"),
    [
        ("TOKEN_EXPIRE_MINUTES", "access_token_expire_minutes", "60", 60),
        ("ACCESS_TOKEN_EXPIRE_MINUTES", "access_token_expire_minutes", "60", 60),
        ("OIDC_ISSUER", "oidc_discovery_url", "https://idp.test", "https://idp.test"),
        ("OIDC_DISCOVERY_URL", "oidc_discovery_url", "https://idp.test", "https://idp.test"),
        ("OIDC_SCOPE", "oidc_scopes", "openid", "openid"),
        ("OIDC_ONLY", "oidc_local_login_disabled", "true", True),
        ("SMTP_FROM", "smtp_from_email", "ui@example.test", "ui@example.test"),
        ("SMTP_RECIPIENTS", "smtp_recipient_email", "ops@example.test", "ops@example.test"),
        ("RATE_LIMIT_AUTH_MAX_REQUESTS", "rate_limit_login_max_attempts", "3", 3),
        ("RATE_LIMIT_LOGIN_MAX_ATTEMPTS", "rate_limit_login_max_attempts", "3", 3),
    ],
)
def test_standard_and_former_variable_names(
    monkeypatch: pytest.MonkeyPatch, variable: str, field: str, value: str, expected: object
) -> None:
    """A renamed setting is read from its standard name and from its former one."""
    monkeypatch.setenv(variable, value)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert getattr(settings, field) == expected
    assert field in settings.model_fields_set


@pytest.mark.parametrize(
    ("security", "use_tls", "use_starttls"),
    [("none", False, False), ("starttls", False, True), ("tls", True, False)],
)
def test_smtp_security_pins_both_flags(
    monkeypatch: pytest.MonkeyPatch, security: str, use_tls: bool, use_starttls: bool
) -> None:
    """SMTP_SECURITY sets both SMTP flags, which the UI then shows locked."""
    monkeypatch.setenv("SMTP_SECURITY", security)
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setattr(app.config, "settings", Settings(_env_file=None))  # type: ignore[call-arg]

    overrides = env_overrides("smtp_")
    assert overrides["use_tls"] is use_tls
    assert overrides["use_starttls"] is use_starttls
    assert "security" not in overrides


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
    explicit = "k" * 32
    assert _resolve_secret_key(explicit, key_file) == explicit


@pytest.mark.parametrize("from_file", [True, False])
def test_a_short_secret_key_stops_the_startup(tmp_path: Path, from_file: bool) -> None:
    """A guessable key would let anyone sign a session; the message does not show it."""
    key_file, short = tmp_path / ".secret_key", "short-key"
    key_file.write_text(short)
    with pytest.raises(ValueError, match="at least 32") as caught:
        _resolve_secret_key("" if from_file else short, key_file)
    assert short not in str(caught.value)


def test_sql_logs_never_show_the_values() -> None:
    """DATABASE_ECHO logs statements only: some values are secrets or hashes."""
    from app.database import engine

    assert engine.sync_engine.hide_parameters


def test_startup_warnings_use_the_log_format(tmp_path: Path) -> None:
    """The warning of the generated SECRET_KEY, logged on import, is already formatted."""
    env = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(Path(app.config.__file__).parents[1]),
        "DATA_DIR": str(tmp_path),
        "PDNS_AUTH_API_KEY": "test-api-key",
    }
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[WARNING] app.config: SECRET_KEY not configured" in result.stderr
