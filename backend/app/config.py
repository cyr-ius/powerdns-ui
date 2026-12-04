"""Application settings, read from the environment and the ``.env`` file."""

import logging
import os
import secrets
import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

GITHUB_REPOSITORY = "cyr-ius/powerdns-ui"
DOCUMENTATION_URL = "https://cyr-ius.github.io/powerdns-ui/"


class Settings(BaseSettings):
    """Application settings; every field can be set by the environment variable of its name."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    access_token_expire_minutes: int = 480
    admin_username: str = "admin"
    algorithm: str = "HS256"
    api_keys_enabled: bool = True
    app_name: str = "PowerDNS UI"
    app_version: str = "Development"
    auth_cookie_name: str = "pdns_token"
    # Cookie carrying the OIDC id_token, replayed as id_token_hint on logout.
    # Not named with the `oidc_` prefix: that namespace is reserved for the
    # connector fields mirrored onto the OidcSettings row (see env_overrides).
    id_token_cookie_name: str = "pdns_id_token"
    # Data directory: SQLite database, generated signing key, startup lock.
    data_dir: Path = Path("/var/lib/powerdns-ui")
    # Empty: a SQLite database in data_dir.
    database_url: str = ""
    log_level: str = "INFO"
    # Required: no default secret, the application refuses to start without it.
    # Checked by a field validator rather than left without default: a missing
    # field error would print every setting read, secrets included.
    pdns_auth_api_key: SecretStr = Field(default=SecretStr(""), validate_default=True)
    pdns_auth_api_url: str = "http://pdns:8081"
    # Empty: a random key is generated once and kept in data_dir (see get_settings).
    secret_key: SecretStr = SecretStr("")
    swagger_enabled: bool = False
    # Asks GitHub for the latest release (outgoing call, through HTTPS_PROXY).
    update_check_enabled: bool = True
    # Audit log retention; 0 keeps everything (default: nothing is ever purged).
    audit_retention_days: int = Field(default=0, ge=0)
    audit_max_events: int = Field(default=0, ge=0)

    # OIDC / SMTP connectors are configured from the settings screens and stored
    # in the database. Any field supplied here (environment or .env) overrides
    # the stored value and is exposed as read-only in the UI, so an operator can
    # pin all or part of the configuration from the deployment manifest.
    oidc_enabled: bool = False
    oidc_client_id: str = ""
    oidc_client_secret: SecretStr = SecretStr("")
    oidc_discovery_url: str = ""
    oidc_redirect_uri: str = ""
    oidc_scopes: str = "openid email profile"
    oidc_local_login_disabled: bool = False
    # RP-initiated logout: when set, the browser is sent to the provider's
    # end_session_endpoint on logout so the SSO session is terminated too, not
    # just ours. Leave empty to only perform the local logout.
    oidc_post_logout_redirect_uri: str = ""

    smtp_enabled: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str = ""
    smtp_recipient_email: str = ""
    smtp_use_tls: bool = False
    smtp_use_starttls: bool = True
    smtp_alert_actions: str = ""  # Comma-separated filters, e.g. "login,logout,delete".
    smtp_alert_resources: str = ""
    smtp_alert_statuses: str = ""

    # Reverse proxy: comma-separated trusted proxy IPs/CIDRs (e.g.
    # "10.0.0.0/8,172.16.0.0/12"). X-Forwarded-For is honoured only when the
    # direct peer matches one of these; otherwise it is ignored to prevent
    # client IP spoofing. Leave empty when not behind a proxy.
    trusted_proxies: str = ""
    rate_limit_enabled: bool = True
    rate_limit_max_requests: int = 300
    rate_limit_window_seconds: int = 60
    rate_limit_login_max_attempts: int = 10
    rate_limit_login_window_seconds: int = 300
    rate_limit_login_path: str = "/api/auth/login"

    @field_validator("pdns_auth_api_key")
    @classmethod
    def _api_key_not_blank(cls, value: SecretStr) -> SecretStr:
        """Refuse an empty PowerDNS API key, as left by a copied .env.example."""
        if not value.get_secret_value().strip():
            raise ValueError("PDNS_AUTH_API_KEY must be set to the api-key of PowerDNS")
        return value

    @model_validator(mode="after")
    def _default_database_url(self) -> Settings:
        """Store the database in data_dir when no URL is given."""
        if not self.database_url:
            self.database_url = f"sqlite+aiosqlite:///{self.data_dir}/database.db"
        return self

    @property
    def secret_key_file(self) -> Path:
        """Return the file that keeps the generated signing key."""
        return self.data_dir / ".secret_key"


def _resolve_secret_key(value: str, secret_key_file: Path) -> str:
    """Return a strong JWT signing key.

    If ``SECRET_KEY`` was supplied (env/.env) we trust it. Otherwise we generate
    a random key once and persist it under ``data_dir`` so that already-issued
    tokens survive restarts.
    """
    if value:
        return value
    try:
        if secret_key_file.is_file():
            existing = secret_key_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing
    except OSError:
        pass
    generated = secrets.token_urlsafe(64)
    try:
        secret_key_file.parent.mkdir(parents=True, exist_ok=True)
        # Write the key to a private (0600) temporary file, then hard-link it into
        # place: the link is atomic and fails if another worker created the key
        # first, so every worker ends up signing with the same key.
        fd, tmp_path = tempfile.mkstemp(dir=secret_key_file.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(generated)
            os.link(tmp_path, secret_key_file)
        finally:
            os.unlink(tmp_path)
        logger.warning(
            "SECRET_KEY not configured — generated a random signing key and "
            "persisted it to %s. Set SECRET_KEY explicitly for multi-instance "
            "deployments.",
            secret_key_file,
        )
    except FileExistsError:
        return secret_key_file.read_text(encoding="utf-8").strip() or generated
    except OSError:
        logger.warning(
            "SECRET_KEY not configured and a generated key could not be "
            "persisted to %s — using an ephemeral key (tokens will be "
            "invalidated on restart).",
            secret_key_file,
        )
    return generated


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings, with a resolved signing key."""
    s = Settings()
    s.secret_key = SecretStr(
        _resolve_secret_key(s.secret_key.get_secret_value(), s.secret_key_file)
    )
    return s


settings = get_settings()


def env_overrides(prefix: str) -> dict[str, object]:
    """Return the ``prefix``-scoped settings explicitly supplied by the operator.

    ``model_fields_set`` only holds fields fed by the environment or ``.env``,
    never the class defaults — so an untouched connector yields ``{}`` and keeps
    its database-backed configuration. Keys are returned without the prefix, i.e.
    ready to be applied onto the matching ``OidcSettings``/``SmtpSettings`` row.
    """
    overrides: dict[str, object] = {}
    for name in settings.model_fields_set:
        if name.startswith(prefix):
            value = getattr(settings, name)
            # The database rows store the clear value of a secret.
            if isinstance(value, SecretStr):
                value = value.get_secret_value()
            overrides[name[len(prefix) :]] = value
    return overrides
