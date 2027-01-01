"""Tests of the audit log: retention, sorted listing and PowerDNS log parsing."""

import asyncio
import smtplib
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from sqlmodel import delete, select

from app.database import async_session, engine, init_db
from app.models.audit_log import AuditLog
from app.models.smtp_settings import SmtpSettings
from app.models.syslog_settings import SyslogSettings
from app.services import audit_service
from app.services.audit_service import list_audit_logs, parse_pdns_log_line, purge_audit_log


def test_audit_log_retention_by_age_and_by_count() -> None:
    """Old entries go, then only the newest ones are kept; 0 disables a limit."""
    now = datetime.now(UTC)

    async def scenario() -> tuple[int, list[str], int]:
        await init_db()
        try:
            async with async_session() as db:
                await db.exec(delete(AuditLog))  # type: ignore[arg-type]
                for name, age in (("old", 400), ("a", 3), ("b", 2), ("c", 1)):
                    entry = AuditLog(username=name, action="t", resource_type="t")
                    entry.created_at = now - timedelta(days=age)
                    db.add(entry)
                await db.commit()
                untouched = await purge_audit_log(db, 0, 0)
                await purge_audit_log(db, 365, 2)
                kept = (await db.exec(select(AuditLog.username))).all()
                return untouched, sorted(kept), len(kept)
        finally:
            await engine.dispose()

    untouched, kept, count = asyncio.run(scenario())
    assert untouched == 0
    assert kept == ["b", "c"]
    assert count == 2


def test_audit_log_list_sorts_by_a_column_in_both_directions() -> None:
    """The newest entries come first by default; another column sorts the whole log."""
    now = datetime.now(UTC)

    async def scenario() -> tuple[list[str], list[str], list[str]]:
        await init_db()
        try:
            async with async_session() as db:
                for name, age in (("bob", 1), ("alice", 3), ("carol", 2)):
                    entry = AuditLog(username=name, action="sort-test", resource_type="t")
                    entry.created_at = now - timedelta(days=age)
                    db.add(entry)
                await db.commit()

                async def names(**sort: str) -> list[str]:
                    logs = await list_audit_logs(db, action="sort-test", **sort)  # type: ignore[arg-type]
                    return [log.username for log in logs]

                return (
                    await names(),
                    await names(sort="username", order="asc"),
                    await names(sort="username"),
                )
        finally:
            await engine.dispose()

    newest_first, by_name, by_name_desc = asyncio.run(scenario())
    assert newest_first == ["bob", "carol", "alice"]
    assert by_name == ["alice", "bob", "carol"]
    assert by_name_desc == ["carol", "bob", "alice"]


def test_pdns_log_line_gives_its_full_date() -> None:
    """The `ts` field becomes an ISO date in UTC; a line without it has no date."""
    line = parse_pdns_log_line(
        'Aug 02 19:55:03 msg="Packet denied" subsystem="receiver0" prio="Error"'
        ' ts="1785693303.307" key="dyndns"'
    )
    assert line["date"] == "2026-08-02T17:55:03.307000+00:00"
    assert line["timestamp"] == "Aug 02 19:55:03"
    assert line["prio"] == "Error"
    assert line["fields"] == {"key": "dyndns"}
    assert parse_pdns_log_line('msg="Hi" ts="not-a-number"')["date"] is None
    assert parse_pdns_log_line("Freeform banner")["date"] is None


@pytest.mark.parametrize("use_tls", [True, False])
def test_smtp_verifies_the_certificate_of_the_relay(
    monkeypatch: pytest.MonkeyPatch, use_tls: bool
) -> None:
    """TLS and STARTTLS check the certificate and the host name before the password is sent."""
    relay = MagicMock()
    monkeypatch.setattr(smtplib, "SMTP_SSL" if use_tls else "SMTP", relay)
    audit_service.send_test_email(
        SmtpSettings(host="relay.test", recipient_email="a@b.test", use_tls=use_tls)
    )
    connection = relay.return_value.__enter__.return_value
    context = (relay if use_tls else connection.starttls).call_args.kwargs["context"]
    assert (context.verify_mode, context.check_hostname) == (ssl.CERT_REQUIRED, True)


def test_a_slow_syslog_or_smtp_server_does_not_hold_the_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The audited request goes on while the alerts are sent; both still leave."""
    release, sent = threading.Event(), threading.Semaphore(0)
    finished: list[str] = []

    def slow_send(_cfg: object, entry: AuditLog) -> None:
        release.wait(5)
        finished.append(entry.username)
        sent.release()

    async def settings_of(cfg: SmtpSettings | SyslogSettings) -> SmtpSettings | SyslogSettings:
        return cfg

    monkeypatch.setattr(audit_service, "_send_to_syslog", slow_send)
    monkeypatch.setattr(audit_service, "_send_audit_email", slow_send)
    syslog, smtp = SyslogSettings(enabled=True), SmtpSettings(enabled=True)
    monkeypatch.setattr(audit_service, "get_syslog_settings", lambda db: settings_of(syslog))
    monkeypatch.setattr(audit_service, "get_smtp_settings", lambda db: settings_of(smtp))

    async def scenario() -> list[str]:
        await init_db()
        try:
            async with async_session() as db:
                await audit_service.log_action(db, "slow-relay", "t", "t")
                return list(finished)
        finally:
            await engine.dispose()

    assert asyncio.run(scenario()) == []
    release.set()
    assert all(sent.acquire(timeout=5) for _ in range(2))
    assert finished == ["slow-relay", "slow-relay"]


def test_an_audited_value_cannot_forge_a_line_or_a_field(monkeypatch: pytest.MonkeyPatch) -> None:
    """The name typed at the login page is logged: it must stay inside its own field."""
    forged = "eve\nStatus    : success\u2028x status=success"
    entry = AuditLog(username=forged, action="login", resource_type="auth", status="failure")
    plain = AuditLog(username="bob", action="t", resource_type="zone", resource_id="a.test.")
    bodies: list[str] = []
    monkeypatch.setattr(
        audit_service, "_send_email", lambda _cfg, _subject, body: bodies.append(body)
    )
    audit_service._send_audit_email(SmtpSettings(host="h", recipient_email="a@b.test"), entry)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as server:
        server.bind(("127.0.0.1", 0))
        server.settimeout(5)
        cfg = SyslogSettings(host="127.0.0.1", port=server.getsockname()[1], protocol="udp")
        audit_service._send_to_syslog(cfg, entry)
        audit_service._send_to_syslog(cfg, plain)
        lines = [server.recv(4096).decode().rstrip("\0") for _ in range(2)]

    assert [line.split(":")[0].strip() for line in bodies[0].splitlines()] == [
        "User",
        "Action",
        "Resource",
        "Status",
        "Date",
    ]
    assert len(lines[0].splitlines()) == 1
    assert 'x status=success" action=login resource=auth status=failure' in lines[0]
    assert lines[1].endswith("user=bob action=t resource=zone:a.test. status=success")
