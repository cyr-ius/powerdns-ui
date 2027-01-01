"""Zone access control shared by the zone routers."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import HTTPException, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dependencies import (
    AuditLoggerDep,
    CurrentUser,
    SessionDep,
)
from app.exceptions import AppError
from app.models.user import User
from app.services import admin_service
from app.services.audit_service import AuditLogger
from app.services.pdns_service import pdns_error_detail, pdns_request
from app.services.zone_access_service import ROLE_LEVELS, check_zone_id

SERVER = "/servers/localhost"


def pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="Resource not found")
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


@asynccontextmanager
async def audited(
    audit: AuditLogger,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any] | None = None,
) -> AsyncIterator[None]:
    """Audit a change made in PowerDNS; its error becomes an HTTP error for the client."""
    try:
        yield
    except httpx.HTTPStatusError as exc:
        error = pdns_error_handler(exc)
        details = {**(details or {}), "detail": error.detail}
        await audit.failure(action, resource_type, resource_id, details)
        raise error from exc
    except AppError as exc:
        details = {**(details or {}), "detail": exc.detail}
        await audit.failure(action, resource_type, resource_id, details)
        raise
    await audit.success(action, resource_type, resource_id, details)


@dataclass
class ZoneAccess:
    """The zone fetched from PowerDNS and the caller's effective role on it."""

    zone: dict[str, Any]
    role: str


async def _check_zone_access(
    zone_id: str,
    user: User,
    db: AsyncSession,
    audit: AuditLogger | None,
    action: str,
    resource_type: str,
) -> ZoneAccess:
    """Return the zone and the caller's role on it, or refuse (404 or 403)."""
    check_zone_id(zone_id)
    try:
        zone: dict[str, Any] = await pdns_request("GET", f"{SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        http_exc = pdns_error_handler(exc)
        if audit:
            await audit.failure(action, resource_type, zone_id, {"detail": http_exc.detail})
        raise http_exc from exc
    if user.is_admin:
        return ZoneAccess(zone, "admin")
    account = zone.get("account") or ""
    ua = await admin_service.get_user_role_for_account(db, user.id, account)  # type: ignore[arg-type]
    if ua is None:
        if audit:
            await audit.failure(
                action, resource_type, zone_id, {"detail": "Access denied to this zone"}
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this zone",
        )
    return ZoneAccess(zone, str(ua.role))


def zone_access(
    minimum: str | None = None, action: str | None = None, resource_type: str = "zone"
) -> Callable[..., Awaitable[ZoneAccess]]:
    """Build a dependency that checks the caller's role on the ``zone_id`` zone.

    ``minimum`` is the lowest role allowed (none: any member of the zone's
    account). With ``action``, a refusal is written to the audit log under that
    action and ``resource_type``.
    """

    async def dependency(
        zone_id: str,
        current_user: CurrentUser,
        db: SessionDep,
        audit: AuditLoggerDep,
    ) -> ZoneAccess:
        """Check the role of the current user on the zone of the path."""
        return await require_zone_role(
            zone_id, current_user, db, audit if action else None, action, minimum, resource_type
        )

    return dependency


async def require_zone_role(
    zone_id: str,
    user: User,
    db: AsyncSession,
    audit: AuditLogger | None,
    action: str | None = None,
    minimum: str | None = None,
    resource_type: str = "zone",
) -> ZoneAccess:
    """Return the zone and the user's role on it, or refuse (404 or 403).

    ``minimum`` is the lowest role allowed (none: any member of the zone's
    account). With ``audit``, a refusal is written to the audit log under
    ``action`` and ``resource_type``.
    """
    access = await _check_zone_access(zone_id, user, db, audit, action or "access", resource_type)
    if minimum and ROLE_LEVELS.get(access.role, -1) < ROLE_LEVELS[minimum]:
        if audit:
            await audit.failure(
                action or "access",
                resource_type,
                zone_id,
                {"detail": "Insufficient rights for this operation"},
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient rights for this operation",
        )
    return access
