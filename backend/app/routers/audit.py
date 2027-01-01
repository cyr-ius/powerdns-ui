"""Audit routes (super admins only): audit log, PowerDNS logs, syslog and SMTP."""

import logging
import smtplib
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.concurrency import run_in_threadpool

from app.dependencies import AuditLoggerDep, SessionDep, get_current_admin
from app.models.smtp_settings import SmtpSettings
from app.pagination import SortOrder
from app.schemas.audit import (
    AuditLogResponse,
    PdnsLogEntry,
    SmtpSettingsResponse,
    SmtpSettingsUpdate,
    SmtpTestResult,
    SyslogSettingsResponse,
    SyslogSettingsUpdate,
)
from app.services import audit_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/audit", dependencies=[Depends(get_current_admin)])


@router.get("", response_model=list[AuditLogResponse])
async def list_audit_logs(
    db: SessionDep,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    username: Annotated[str | None, Query(max_length=50)] = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
    resource_type: Annotated[str | None, Query(max_length=64)] = None,
    status: Annotated[str | None, Query(max_length=16)] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    sort: Annotated[audit_service.AuditSortColumn, Query()] = "created_at",
    order: Annotated[SortOrder, Query()] = "desc",
) -> list[Any]:
    """Return a page of the audit log, newest first unless sort and order say otherwise."""
    return await audit_service.list_audit_logs(
        db,
        skip=skip,
        limit=limit,
        username=username,
        action=action,
        resource_type=resource_type,
        status=status,
        date_from=date_from,
        date_to=date_to,
        sort=sort,
        order=order,
    )


@router.get("/count")
async def count_audit_logs(
    db: SessionDep,
    username: Annotated[str | None, Query(max_length=50)] = None,
    action: Annotated[str | None, Query(max_length=64)] = None,
    resource_type: Annotated[str | None, Query(max_length=64)] = None,
    status: Annotated[str | None, Query(max_length=16)] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict[str, Any]:
    """Return the number of audit entries matching the filters."""
    count = await audit_service.count_audit_logs(
        db,
        username=username,
        action=action,
        resource_type=resource_type,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )
    return {"count": count}


@router.get("/pdns-logs", response_model=list[PdnsLogEntry])
async def get_pdns_logs() -> list[dict[str, Any]]:
    """Return the recent PowerDNS log messages, parsed."""
    return await audit_service.get_pdns_logs()


@router.get("/syslog", response_model=SyslogSettingsResponse)
async def get_syslog_settings(
    db: SessionDep,
) -> SyslogSettingsResponse:
    """Return the syslog forwarding settings."""
    cfg = await audit_service.get_syslog_settings(db)
    if cfg:
        return SyslogSettingsResponse(
            enabled=cfg.enabled,
            host=cfg.host,
            port=cfg.port,
            protocol=cfg.protocol,
            facility=cfg.facility,
            app_name=cfg.app_name,
        )
    return SyslogSettingsResponse(
        enabled=False,
        host="localhost",
        port=514,
        protocol="udp",
        facility="local0",
        app_name="pdns-ui",
    )


@router.put("/syslog", response_model=SyslogSettingsResponse)
async def update_syslog_settings(
    payload: SyslogSettingsUpdate,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> SyslogSettingsResponse:
    """Store the syslog forwarding settings."""
    cfg = await audit_service.upsert_syslog_settings(db, payload.model_dump())
    await audit.success("update", "syslog_settings", details=payload.model_dump())
    return SyslogSettingsResponse(
        enabled=cfg.enabled,
        host=cfg.host,
        port=cfg.port,
        protocol=cfg.protocol,
        facility=cfg.facility,
        app_name=cfg.app_name,
    )


def _smtp_response(cfg: SmtpSettings) -> SmtpSettingsResponse:
    """Return the SMTP settings without the password."""
    return SmtpSettingsResponse(
        enabled=cfg.enabled,
        host=cfg.host,
        port=cfg.port,
        username=cfg.username,
        password_set=bool(cfg.password),
        from_email=cfg.from_email,
        recipient_email=cfg.recipient_email,
        use_tls=cfg.use_tls,
        use_starttls=cfg.use_starttls,
        alert_actions=audit_service.parse_filter_list(cfg.alert_actions),
        alert_resources=audit_service.parse_filter_list(cfg.alert_resources),
        alert_statuses=audit_service.parse_filter_list(cfg.alert_statuses),
        env_locked=audit_service.smtp_env_locked_fields(),
    )


@router.get("/smtp", response_model=SmtpSettingsResponse)
async def get_smtp_settings(
    db: SessionDep,
) -> SmtpSettingsResponse:
    """Return the SMTP connector settings, the environment applied."""
    cfg = await audit_service.get_smtp_settings(db)
    return _smtp_response(cfg or SmtpSettings(id=1))


@router.put("/smtp", response_model=SmtpSettingsResponse)
async def update_smtp_settings(
    payload: SmtpSettingsUpdate,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> SmtpSettingsResponse:
    """Store the SMTP connector settings."""
    cfg = await audit_service.upsert_smtp_settings(db, payload.model_dump())
    await audit.success("update", "smtp_settings")
    return _smtp_response(cfg)


@router.post("/smtp/test", response_model=SmtpTestResult)
async def test_smtp_settings(
    payload: SmtpSettingsUpdate,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> SmtpTestResult:
    """Send a probe e-mail using the submitted settings.

    The form is tested as displayed — the settings need not be saved first —
    except for fields pinned by the environment, which always win.
    """
    cfg = await audit_service.build_smtp_test_config(db, payload.model_dump())
    try:
        await run_in_threadpool(audit_service.send_test_email, cfg)
    except ValueError as exc:  # incomplete settings: our own message
        await audit.failure("test", "smtp_settings", details={"detail": str(exc)})
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (smtplib.SMTPException, OSError) as exc:
        # The reason (server answer, network or TLS error) goes to the audit log
        # and the server log only, never to the response.
        logger.warning("SMTP test to %s:%s failed: %r", cfg.host, cfg.port, exc)
        await audit.failure("test", "smtp_settings", details={"detail": str(exc)})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SMTP test failed: see the audit log for the reason",
        ) from exc

    await audit.success("test", "smtp_settings", cfg.recipient_email)
    return SmtpTestResult(sent=True, recipient=cfg.recipient_email)
