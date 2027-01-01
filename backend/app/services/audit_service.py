"""Audit log, its forwarding to syslog and its e-mail alerts."""

import json
import logging
import logging.handlers
import re
import smtplib
import socket
import ssl
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email.mime.text import MIMEText
from threading import BoundedSemaphore
from typing import Any, Literal

import httpx
from sqlmodel import delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import env_overrides, settings
from app.exceptions import SecretRequiredError
from app.models.audit_log import AuditLog
from app.models.smtp_settings import SmtpSettings
from app.models.syslog_settings import SyslogSettings
from app.services.pdns_service import pdns_request

# Columns the audit log can be sorted by (each one is a column of AuditLog).
AuditSortColumn = Literal[
    "created_at", "username", "action", "resource_type", "resource_id", "ip_address", "status"
]

logger = logging.getLogger(__name__)

# Keep a failing server from holding the thread that sends the alerts.
_SMTP_TIMEOUT = 10
_SYSLOG_TIMEOUT = 10

_FACILITIES = {
    "kern": 0,
    "user": 1,
    "mail": 2,
    "daemon": 3,
    "auth": 4,
    "syslog": 5,
    "lpr": 6,
    "news": 7,
    "uucp": 8,
    "cron": 9,
    "local0": 16,
    "local1": 17,
    "local2": 18,
    "local3": 19,
    "local4": 20,
    "local5": 21,
    "local6": 22,
    "local7": 23,
}


# The retention is applied at most once per interval and per process: a purge
# on every entry would cost a scan of the table for each action.
PURGE_INTERVAL_S = 3600.0
_last_purge = 0.0


async def purge_audit_log(db: AsyncSession, retention_days: int, max_events: int) -> int:
    """Delete the entries older than ``retention_days`` and beyond the newest ``max_events``.

    A limit of 0 is not applied. Returns the number of entries deleted.
    """
    deleted = 0
    if retention_days:
        cutoff = datetime.now(UTC) - timedelta(days=retention_days)
        result = await db.exec(delete(AuditLog).where(AuditLog.created_at < cutoff))  # type: ignore[arg-type]
        deleted += result.rowcount
    if max_events:
        oldest_kept = await db.exec(
            select(AuditLog.id)
            .order_by(AuditLog.id.desc())  # type: ignore[union-attr]
            .offset(max_events - 1)
            .limit(1)
        )
        boundary = oldest_kept.first()
        if boundary is not None:
            result = await db.exec(delete(AuditLog).where(AuditLog.id < boundary))  # type: ignore[arg-type, operator]
            deleted += result.rowcount
    await db.commit()
    return deleted


async def _apply_retention(db: AsyncSession) -> None:
    """Purge the audit log by AUDIT_RETENTION_DAYS and AUDIT_MAX_EVENTS, now and then."""
    global _last_purge
    if not (settings.audit_retention_days or settings.audit_max_events):
        return
    now = time.monotonic()
    if _last_purge and now - _last_purge < PURGE_INTERVAL_S:
        return
    _last_purge = now
    deleted = await purge_audit_log(db, settings.audit_retention_days, settings.audit_max_events)
    if deleted:
        logger.info("Audit log retention: %s entries deleted", deleted)


class _Forwarder:
    """Sends audit entries to a server, one by one, in a thread of its own.

    A slow server delays neither the request nor the event loop. Beyond
    ``MAX_PENDING`` entries waiting, the next ones are not sent: they stay in the
    audit log of the database.
    """

    MAX_PENDING = 1000

    def __init__(self, name: str) -> None:
        """Name the destination; the thread starts with the first entry."""
        self._name = name
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"audit-{name}")
        self._slots = BoundedSemaphore(self.MAX_PENDING)

    def submit[Config](
        self, send: Callable[[Config, AuditLog], None], cfg: Config, entry: AuditLog
    ) -> None:
        """Queue an entry, or drop it with a warning when too many are waiting."""
        if not self._slots.acquire(blocking=False):
            logger.warning("Too many audit events waiting: one is not sent by %s", self._name)
            return
        future = self._executor.submit(send, cfg, entry)
        future.add_done_callback(lambda _: self._slots.release())


_syslog_forwarder = _Forwarder("syslog")
_mail_forwarder = _Forwarder("mail")


async def log_action(
    db: AsyncSession,
    username: str,
    action: str,
    resource_type: str,
    user_id: int | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    status: str = "success",
) -> None:
    """Record an action, then forward it to syslog and by e-mail when configured."""
    entry = AuditLog(
        username=username,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details=json.dumps(details, ensure_ascii=False) if details else None,
        ip_address=ip_address,
        status=status,
    )
    db.add(entry)
    await db.commit()
    await _apply_retention(db)

    # Copies: the threads must not touch the objects of the session.
    entry = AuditLog(**entry.model_dump())
    syslog_cfg = await get_syslog_settings(db)
    if syslog_cfg and syslog_cfg.enabled:
        syslog_cfg = SyslogSettings(**syslog_cfg.model_dump())
        _syslog_forwarder.submit(_send_to_syslog, syslog_cfg, entry)

    smtp_cfg = await get_smtp_settings(db)
    if smtp_cfg and smtp_cfg.enabled and _matches_alert_filters(smtp_cfg, entry):
        _mail_forwarder.submit(_send_audit_email, smtp_cfg, entry)


class AuditLogger:
    """Audit context pre-filled with the user's info and IP."""

    def __init__(
        self,
        db: AsyncSession,
        username: str,
        user_id: int | None = None,
        ip: str | None = None,
    ) -> None:
        """Bind the logger to the user and the client address of a request."""
        self.db = db
        self.username = username
        self.user_id = user_id
        self.ip = ip

    async def log(
        self,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        status: str = "success",
    ) -> None:
        """Record an action of the bound user."""
        await log_action(
            self.db,
            username=self.username,
            user_id=self.user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            ip_address=self.ip,
            status=status,
        )

    async def success(
        self,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record a successful action of the bound user."""
        await self.log(action, resource_type, resource_id, details, "success")

    async def failure(
        self,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record a refused or failed action of the bound user."""
        await self.log(action, resource_type, resource_id, details, "failure")


# Line breaks and control characters, which end a line for some readers.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _one_line(value: object) -> str:
    """Return a value with its line breaks and control characters escaped."""
    return _CONTROL_RE.sub(lambda m: m[0].encode("unicode_escape").decode(), str(value))


def _syslog_field(value: str) -> str:
    """Return a value that cannot be read as another field: quoted when needed."""
    text = _one_line(value)
    return json.dumps(text, ensure_ascii=False) if re.search(r'[\s="]', text) else text


def _send_to_syslog(cfg: SyslogSettings, entry: AuditLog) -> None:
    """Forward an audit entry to the configured syslog server; errors are only logged."""
    facility = _FACILITIES.get(cfg.facility, 16)
    socktype = socket.SOCK_DGRAM if cfg.protocol == "udp" else socket.SOCK_STREAM
    try:
        handler = logging.handlers.SysLogHandler(
            address=(cfg.host, cfg.port),
            facility=facility,
            socktype=socktype,
            timeout=_SYSLOG_TIMEOUT,
        )
        syslog_logger = logging.getLogger(cfg.app_name)
        syslog_logger.addHandler(handler)
        syslog_logger.setLevel(logging.INFO)
        user = _syslog_field(entry.username)
        msg = f"user={user} action={entry.action} resource={entry.resource_type}"
        if entry.resource_id:
            msg += f":{_syslog_field(entry.resource_id)}"
        if entry.ip_address:
            msg += f" ip={entry.ip_address}"
        msg += f" status={entry.status}"
        if entry.details:
            msg += f" details={_one_line(entry.details)}"
        syslog_logger.info(msg)
        handler.close()
        syslog_logger.removeHandler(handler)
    except Exception as exc:
        logger.warning("Cannot send the audit event to syslog: %s", exc)


def parse_filter_list(raw: str) -> list[str]:
    """Decode a stored JSON list of alert filters; anything else is no filter."""
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []
    except json.JSONDecodeError, ValueError:
        return []


def _matches_alert_filters(cfg: SmtpSettings, entry: AuditLog) -> bool:
    """Tell whether an audit entry passes the action, resource and status filters."""
    actions = parse_filter_list(cfg.alert_actions)
    resources = parse_filter_list(cfg.alert_resources)
    statuses = parse_filter_list(cfg.alert_statuses)
    if actions and entry.action not in actions:
        return False
    if resources and entry.resource_type not in resources:
        return False
    if statuses and entry.status not in statuses:
        return False
    return True


_SMTP_LIST_FIELDS = ("alert_actions", "alert_resources", "alert_statuses")


def smtp_env_locked_fields() -> list[str]:
    """SMTP fields pinned by the environment: the UI renders them read-only."""
    return sorted(env_overrides("smtp_"))


def _normalize_smtp_override(field: str, value: object) -> object:
    """Turn a comma-separated filter of the environment into the stored JSON list."""
    # The alert filters are stored as JSON arrays but are supplied as a
    # comma-separated list in the environment (SMTP_ALERT_ACTIONS="login,logout").
    if field in _SMTP_LIST_FIELDS and isinstance(value, str):
        return json.dumps([item.strip() for item in value.split(",") if item.strip()])
    return value


async def _load_smtp_row(db: AsyncSession) -> SmtpSettings | None:
    """Return the stored SMTP settings row, without the environment."""
    result = await db.exec(select(SmtpSettings).where(SmtpSettings.id == 1))
    return result.first()


async def get_smtp_settings(db: AsyncSession) -> SmtpSettings | None:
    """Stored SMTP configuration with the environment applied on top.

    The merge happens on a detached copy so that environment-provided values are
    never written back to the database: unsetting the variable must restore the
    stored configuration.
    """
    row = await _load_smtp_row(db)
    overrides = env_overrides("smtp_")
    if row is None and not overrides:
        return None
    merged = SmtpSettings(**row.model_dump()) if row else SmtpSettings(id=1)
    for key, value in overrides.items():
        setattr(merged, key, _normalize_smtp_override(key, value))
    return merged


async def upsert_smtp_settings(db: AsyncSession, data: dict[str, Any]) -> SmtpSettings:
    """Store the SMTP settings; an empty password keeps the stored one."""
    # The password is never sent to the browser, so the form sends it back empty.
    if not data.get("password"):
        data = {k: v for k, v in data.items() if k != "password"}
        await _stored_password_for(db, data)
    for key in _SMTP_LIST_FIELDS:
        if key in data and isinstance(data[key], list):
            data[key] = json.dumps(data[key])
    # Environment-pinned fields are authoritative; ignore whatever the client
    # submitted for them rather than persisting a value that would be shadowed.
    locked = env_overrides("smtp_")
    data = {k: v for k, v in data.items() if k not in locked}
    existing = await _load_smtp_row(db)
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        db.add(existing)
    else:
        existing = SmtpSettings(id=1, **data)
        db.add(existing)
    await db.commit()
    await db.refresh(existing)
    return await get_smtp_settings(db)  # type: ignore[return-value]


def build_smtp_config(data: dict[str, Any]) -> SmtpSettings:
    """Turn a submitted SMTP form into a transient config, environment applied.

    Used to probe settings that have not been saved yet; the environment-pinned
    fields still win, exactly as they would once stored.
    """
    values = dict(data)
    for key in _SMTP_LIST_FIELDS:
        if isinstance(values.get(key), list):
            values[key] = json.dumps(values[key])
    for key, value in env_overrides("smtp_").items():
        values[key] = _normalize_smtp_override(key, value)
    return SmtpSettings(id=1, **values)


# Where the password goes: changing one of them requires the password again.
_SMTP_SECRET_SCOPE = ("host", "port", "username")


async def _stored_password_for(db: AsyncSession, data: dict[str, Any]) -> str:
    """Return the stored password, if it may be used with these settings.

    It is kept only for the same relay and account: otherwise a changed host
    would receive the stored password at login.
    """
    stored = await get_smtp_settings(db)
    if stored is None or not stored.password:
        return ""
    effective = {**data, **env_overrides("smtp_")}
    if any(
        effective.get(field, getattr(stored, field)) != getattr(stored, field)
        for field in _SMTP_SECRET_SCOPE
    ):
        raise SecretRequiredError("Type the password again: the server or the user name changed")
    return stored.password


async def build_smtp_test_config(db: AsyncSession, data: dict[str, Any]) -> SmtpSettings:
    """Like build_smtp_config, with the stored password when none was typed."""
    if not data.get("password"):
        data = {**data, "password": await _stored_password_for(db, data)}
    return build_smtp_config(data)


def _send_email(cfg: SmtpSettings, subject: str, body: str) -> None:
    """Deliver a message through the configured relay. Raises on failure.

    With TLS or STARTTLS, the certificate of the relay must be valid for its host:
    otherwise anyone on the path could read the password and the alerts.
    """
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = cfg.from_email or "pdns-ui@localhost"
    msg["To"] = cfg.recipient_email
    if cfg.use_tls:
        with smtplib.SMTP_SSL(
            cfg.host, cfg.port, timeout=_SMTP_TIMEOUT, context=ssl.create_default_context()
        ) as smtp:
            if cfg.username:
                smtp.login(cfg.username, cfg.password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(cfg.host, cfg.port, timeout=_SMTP_TIMEOUT) as smtp:
            if cfg.use_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if cfg.username:
                smtp.login(cfg.username, cfg.password)
            smtp.send_message(msg)


def send_test_email(cfg: SmtpSettings) -> None:
    """Send a probe message so an operator can validate the relay settings.

    Unlike audit alerts, failures are propagated: the caller reports them back to
    the settings screen.
    """
    if not cfg.host or not cfg.recipient_email:
        raise ValueError("SMTP host and recipient e-mail are required")
    _send_email(
        cfg,
        "[pdns-ui] Test message",
        "This is a test message sent from PowerDNS UI.\n"
        "If you received it, the SMTP connector is configured correctly.\n"
        f"Date: {datetime.now()}",
    )


def _send_audit_email(cfg: SmtpSettings, entry: AuditLog) -> None:
    """Send an e-mail alert for an audit entry; errors are only logged."""
    if not cfg.recipient_email or not cfg.host:
        return
    body_lines = [
        f"User      : {_one_line(entry.username)}",
        f"Action    : {entry.action}",
        f"Resource  : {entry.resource_type}",
    ]
    if entry.resource_id:
        body_lines.append(f"Resource ID: {_one_line(entry.resource_id)}")
    if entry.ip_address:
        body_lines.append(f"IP        : {entry.ip_address}")
    body_lines.append(f"Status    : {entry.status}")
    if entry.details:
        body_lines.append(f"Details   : {_one_line(entry.details)}")
    body_lines.append(f"Date      : {entry.created_at}")
    try:
        _send_email(
            cfg,
            f"[pdns-ui] Audit: {entry.action} on {entry.resource_type}",
            "\n".join(body_lines),
        )
    except Exception as exc:
        logger.warning("Cannot send the audit email: %s", exc)


async def list_audit_logs(
    db: AsyncSession,
    skip: int = 0,
    limit: int = 100,
    username: str | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: AuditSortColumn = "created_at",
    order: Literal["asc", "desc"] = "desc",
) -> list[AuditLog]:
    """Return a page of the audit log with the given filters, newest first by default."""
    q = select(AuditLog)
    if username:
        q = q.where(AuditLog.username.contains(username))  # type: ignore[attr-defined]
    if action:
        q = q.where(AuditLog.action == action)
    if resource_type:
        q = q.where(AuditLog.resource_type == resource_type)
    if status:
        q = q.where(AuditLog.status == status)
    if date_from:
        q = q.where(AuditLog.created_at >= date_from)
    if date_to:
        q = q.where(AuditLog.created_at <= date_to)
    column = getattr(AuditLog, sort)
    # The id breaks the ties, in the same direction: the order of a page is stable.
    if order == "desc":
        q = q.order_by(column.desc(), AuditLog.id.desc())  # type: ignore[union-attr]
    else:
        q = q.order_by(column.asc(), AuditLog.id.asc())  # type: ignore[union-attr]
    q = q.offset(skip).limit(limit)
    result = await db.exec(q)
    return list(result.all())


async def count_audit_logs(
    db: AsyncSession,
    username: str | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    status: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> int:
    """Return the number of audit entries matching the given filters."""
    from sqlalchemy import func
    from sqlmodel import select as sel

    q = sel(func.count()).select_from(AuditLog)
    if username:
        q = q.where(AuditLog.username.contains(username))  # type: ignore[attr-defined]
    if action:
        q = q.where(AuditLog.action == action)
    if resource_type:
        q = q.where(AuditLog.resource_type == resource_type)
    if status:
        q = q.where(AuditLog.status == status)
    if date_from:
        q = q.where(AuditLog.created_at >= date_from)
    if date_to:
        q = q.where(AuditLog.created_at <= date_to)
    result = await db.exec(q)
    return result.one()


async def get_syslog_settings(db: AsyncSession) -> SyslogSettings | None:
    """Return the syslog forwarding settings, if any."""
    result = await db.exec(select(SyslogSettings).where(SyslogSettings.id == 1))
    return result.first()


async def upsert_syslog_settings(db: AsyncSession, data: dict[str, Any]) -> SyslogSettings:
    """Store the syslog forwarding settings."""
    existing = await get_syslog_settings(db)
    if existing:
        for key, value in data.items():
            setattr(existing, key, value)
        db.add(existing)
    else:
        existing = SyslogSettings(id=1, **data)
        db.add(existing)
    await db.commit()
    await db.refresh(existing)
    return existing


# ── PowerDNS logs ────────────────────────────────────────────────────────────

_PDNS_SERVER = "/servers/localhost"

# PowerDNS 5.x logfmt-style log lines, e.g.:
#   Aug 02 19:55:03 msg="Packet denied" subsystem="receiver0" prio="Error"
#   ts="1785693303.307" key="jerome-dyndns"   (one line)
_LOG_TS_RE = re.compile(r"^(?P<ts>\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+(?P<rest>.*)$")
_LOG_KV_RE = re.compile(r'(?P<key>\w+)="(?P<qval>[^"]*)"|(?P<key2>\w+)=(?P<val>\S+)')


def _epoch_to_iso(value: str | None) -> str | None:
    """Turn the epoch seconds of a log line (`ts="1785693303.307"`) into an ISO date, in UTC."""
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=UTC).isoformat()
    except ValueError, OverflowError, OSError:
        return None


def parse_pdns_log_line(raw: str) -> dict[str, Any]:
    """Split a PowerDNS log line into its timestamp, fields and message."""
    timestamp = None
    rest = raw
    if m := _LOG_TS_RE.match(raw):
        timestamp = m.group("ts")
        rest = m.group("rest")

    fields = {}
    for m in _LOG_KV_RE.finditer(rest):
        key = m.group("key") or m.group("key2")
        value = m.group("qval") if m.group("key") else m.group("val")
        fields[key] = value

    message = fields.pop("msg", None)
    prio = fields.pop("prio", None)
    subsystem = fields.pop("subsystem", None)
    date = _epoch_to_iso(fields.pop("ts", None))

    if message is None:
        # Not a logfmt line (e.g. a backend's freeform banner) — use the text as-is.
        message = rest.strip()
        fields = {}

    return {
        "timestamp": timestamp,
        "date": date,
        "prio": prio,
        "subsystem": subsystem,
        "message": message,
        "fields": fields,
    }


async def get_pdns_logs() -> list[dict[str, Any]]:
    """Return the recent PowerDNS log messages, parsed; none when PowerDNS refuses."""
    try:
        stats = await pdns_request(
            "GET", f"{_PDNS_SERVER}/statistics", params={"includerings": "true"}
        )
    except httpx.HTTPStatusError:
        return []

    for item in stats:
        if item.get("name") == "logmessages" and item.get("type") == "RingStatisticItem":
            entries = []
            for e in item.get("value", []):
                raw = e.get("name", "")
                try:
                    count = int(e.get("value", "0"))
                except ValueError:
                    count = 0
                entries.append({"raw": raw, "count": count, **parse_pdns_log_line(raw)})
            return entries
    return []


# Values of the `security-status` statistic that ask for an upgrade.
_SECURITY_LEVELS = {2: "recommended", 3: "mandatory"}
_SECURITY_MSG_PREFIX = "PowerDNS Security Update"
# The advisory becomes a link in the interface: only a page of the PowerDNS docs.
_ADVISORY_URL_RE = re.compile(r"https://doc\.powerdns\.com/[\w./-]+")


async def get_pdns_security() -> dict[str, Any] | None:
    """Return the security advisory of PowerDNS when it asks for an upgrade, else None.

    The level comes from the `security-status` statistic (2: recommended, 3: mandatory);
    the message and the link of the advisory from the "PowerDNS Security Update" line
    of its log, which also stands in for the statistic when PowerDNS does not give it.
    """
    try:
        stats = await pdns_request(
            "GET", f"{_PDNS_SERVER}/statistics", params={"statistic": "security-status"}
        )
        value = int(stats[0]["value"])
    except httpx.HTTPError, ValueError, KeyError, TypeError, IndexError:
        value = 0  # unknown: the log tells
    level = _SECURITY_LEVELS.get(value)
    if value == 1:  # PowerDNS checked: no upgrade needed, no log to read
        return None

    advisory = next(
        (e for e in await _pdns_logs_or_empty() if e["message"].startswith(_SECURITY_MSG_PREFIX)),
        None,
    )
    if level is None and advisory is not None:
        level = "mandatory" if "Mandatory" in advisory["message"] else "recommended"
    if level is None:
        return None

    status = advisory["fields"].get("status") if advisory else None
    url_match = _ADVISORY_URL_RE.search(status) if status else None
    return {
        "level": level,
        "message": status[:500] if status else None,
        "url": url_match.group(0) if url_match else None,
    }


async def _pdns_logs_or_empty() -> list[dict[str, Any]]:
    """Return the PowerDNS log lines; none when PowerDNS cannot be read."""
    try:
        return await get_pdns_logs()
    except httpx.HTTPError, ValueError:
        return []
