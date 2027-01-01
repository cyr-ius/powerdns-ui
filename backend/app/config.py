"""Application settings, read from the environment and the ``.env`` file."""

import logging
import os
import secrets
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, PrivateAttr, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

GITHUB_REPOSITORY = "cyr-ius/powerdns-ui"
DOCUMENTATION_URL = "https://cyr-ius.github.io/powerdns-ui/"


def _env(name: str, legacy: str) -> AliasChoices:
    """Read a setting from its standard variable, or from its former name."""
    return AliasChoices(name, legacy)


class Settings(BaseSettings):
    """Application settings; every field can be set by the environment variable of its name.

    A few variables were renamed to follow the standard names; their former name
    is still read (see ``_env``). The field names are kept: the ``oidc_`` and
    ``smtp_`` fields are copied by name onto the database rows (``env_overrides``).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_by_name=True,
    )

    access_token_expire_minutes: int = Field(
        default=480, validation_alias=_env("token_expire_minutes", "access_token_expire_minutes")
    )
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
    # Logs every SQL statement (debugging only: it is very verbose).
    database_echo: bool = False
    log_level: str = "INFO"
    # Required: no default secret, the application refuses to start without it.
    # Checked by a field validator rather than left without default: a missing
    # field error would print every setting read, secrets included.
    pdns_auth_api_key: SecretStr = Field(default=SecretStr(""), validate_default=True)
    pdns_auth_api_url: str = "http://pdns:8081"
    # Empty: a random key is generated once and kept in data_dir (see get_settings).
    secret_key: SecretStr = SecretStr("")
    # Where the generated key is kept; empty: data_dir/.secret_key.
    secret_key_file: Path | None = None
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
    # The issuer, or the full URL of its discovery document (former OIDC_DISCOVERY_URL).
    oidc_discovery_url: str = Field(
        default="", validation_alias=_env("oidc_issuer", "oidc_discovery_url")
    )
    oidc_redirect_uri: str = ""
    oidc_scopes: str = Field(
        default="openid email profile", validation_alias=_env("oidc_scope", "oidc_scopes")
    )
    oidc_local_login_disabled: bool = Field(
        default=False, validation_alias=_env("oidc_only", "oidc_local_login_disabled")
    )
    # RP-initiated logout: when set, the browser is sent to the provider's
    # end_session_endpoint on logout so the SSO session is terminated too, not
    # just ours. Leave empty to only perform the local logout.
    oidc_post_logout_redirect_uri: str = ""

    smtp_enabled: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_email: str = Field(default="", validation_alias=_env("smtp_from", "smtp_from_email"))
    smtp_recipient_email: str = Field(
        default="", validation_alias=_env("smtp_recipients", "smtp_recipient_email")
    )
    smtp_use_tls: bool = False
    smtp_use_starttls: bool = True
    # SMTP_SECURITY sets both flags above. Not named smtp_*: it has no column of its own.
    mail_security: Literal["none", "starttls", "tls"] | None = Field(
        default=None, validation_alias="smtp_security"
    )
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
    rate_limit_login_max_attempts: int = Field(
        default=10,
        validation_alias=_env("rate_limit_auth_max_requests", "rate_limit_login_max_attempts"),
    )
    # Per account, whatever the address: above the budget per address, so that one
    # client alone cannot lock a user out.
    rate_limit_login_account_max_attempts: int = 50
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

    @model_validator(mode="after")
    def _apply_mail_security(self) -> Settings:
        """Turn SMTP_SECURITY into the two SMTP flags; it wins over SMTP_USE_*."""
        if self.mail_security is not None:
            # An assignment marks the field as set: it is then pinned in the UI.
            self.smtp_use_tls = self.mail_security == "tls"
            self.smtp_use_starttls = self.mail_security == "starttls"
        return self

    @property
    def key_file(self) -> Path:
        """Return the file that keeps the generated signing key."""
        return self.secret_key_file or self.data_dir / ".secret_key"

    # False for a generated key that could not be written: it dies with the process.
    _secret_key_is_durable: bool = PrivateAttr(default=False)

    @property
    def secret_key_is_durable(self) -> bool:
        """Tell whether the signing key will be the same after a restart."""
        return self._secret_key_is_durable


# HS256 needs a key of 256 bits at least (RFC 7518, section 3.2).
SECRET_KEY_MIN_BYTES = 32


def _checked_secret_key(value: str, source: str | Path) -> str:
    """Return the signing key; a short one stops the startup, without being shown."""
    if len(value.encode()) < SECRET_KEY_MIN_BYTES:
        raise ValueError(
            f"{source}: the signing key must be at least {SECRET_KEY_MIN_BYTES} bytes long. "
            "Leave SECRET_KEY empty to have one generated, or use: openssl rand -base64 48"
        )
    return value


def _is_kept(secret_key: str, secret_key_file: Path) -> bool:
    """Tell whether the key file holds this signing key."""
    try:
        return secret_key_file.read_text(encoding="utf-8").strip() == secret_key
    except OSError:
        return False


def _resolve_secret_key(value: str, secret_key_file: Path) -> str:
    """Return a strong JWT signing key.

    ``SECRET_KEY`` (env/.env) is used when supplied. Otherwise we generate a
    random key once and persist it under ``data_dir`` so that already-issued
    tokens survive restarts. Raises ValueError for a key that is too short.
    """
    if value:
        return _checked_secret_key(value, "SECRET_KEY")
    try:
        if secret_key_file.is_file():
            existing = secret_key_file.read_text(encoding="utf-8").strip()
            if existing:
                return _checked_secret_key(existing, secret_key_file)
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


LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings, with a resolved signing key.

    Logging is configured here, before the first warning of the startup (the
    generated signing key), so that every entry point gets the same format.
    """
    s = Settings()
    logging.basicConfig(level=s.log_level, format=LOG_FORMAT)
    # Alembic lists its plugins at INFO on every start
    logging.getLogger("alembic.runtime.plugins").setLevel(logging.WARNING)
    supplied = s.secret_key.get_secret_value()
    secret_key = _resolve_secret_key(supplied, s.key_file)
    s.secret_key = SecretStr(secret_key)
    s._secret_key_is_durable = bool(supplied) or _is_kept(secret_key, s.key_file)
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
