"""Schemas of the audit log, syslog, PowerDNS logs and SMTP alerts."""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.types import MAX_SMALL_LIST, Email, Host, Keyword, Name, Port, Secret, Text


class AuditLogResponse(BaseModel):
    """One entry of the audit log."""

    id: int
    username: str
    user_id: int | None
    action: str
    resource_type: str
    resource_id: str | None
    details: str | None
    ip_address: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SyslogSettingsResponse(BaseModel):
    """The syslog forwarding settings."""

    enabled: bool
    host: str
    port: int
    protocol: str
    facility: str
    app_name: str


class SyslogSettingsUpdate(BaseModel):
    """Body of the syslog forwarding settings."""

    enabled: bool
    host: Host
    port: Port
    protocol: Keyword
    facility: Keyword
    app_name: Name


class PdnsLogEntry(BaseModel):
    """One line of the PowerDNS log, parsed, with its repeat count."""

    raw: str
    count: int
    timestamp: str | None = None
    # Full date of the line (ISO 8601, UTC), from its `ts` field; None when absent.
    date: str | None = None
    prio: str | None = None
    subsystem: str | None = None
    message: str
    fields: dict[str, str] = {}


class SmtpSettingsResponse(BaseModel):
    """The SMTP connector settings, without the password."""

    enabled: bool
    host: str
    port: int
    username: str
    # Write-only: always empty in a response, password_set tells if one is stored.
    password: str = ""
    password_set: bool = False
    from_email: str
    recipient_email: str
    use_tls: bool
    use_starttls: bool
    alert_actions: list[str] = []
    alert_resources: list[str] = []
    alert_statuses: list[str] = []
    # Fields pinned by environment variables: read-only in the settings screen.
    env_locked: list[str] = []


class SmtpTestResult(BaseModel):
    """Result of a test e-mail."""

    sent: bool
    recipient: str


class SmtpSettingsUpdate(BaseModel):
    """Body of the SMTP connector settings; an empty password keeps the stored one."""

    enabled: bool
    host: Host
    port: Port
    username: Text
    password: Secret
    from_email: Email
    recipient_email: Email
    use_tls: bool
    use_starttls: bool
    alert_actions: list[Keyword] = Field(default=[], max_length=MAX_SMALL_LIST)
    alert_resources: list[Keyword] = Field(default=[], max_length=MAX_SMALL_LIST)
    alert_statuses: list[Keyword] = Field(default=[], max_length=MAX_SMALL_LIST)

    @model_validator(mode="after")
    def recipient_required_when_enabled(self) -> SmtpSettingsUpdate:
        """Require a recipient when the e-mail alerts are enabled."""
        if self.enabled and not self.recipient_email.strip():
            raise ValueError("recipient_email is required when SMTP notifications are enabled")
        return self
