"""Catalog zones: producer catalogs, their member zones, and consumer zones.

A producer catalog lists member zones for the secondaries of its account; a
consumer zone provisions the zones a primary lists in its catalog. Every write
needs the account admin role, on the catalog and on the member zone: it is a
write on the zones of that account. Creating or changing a consumer needs a super
admin: its primary creates zones of any name on the server. The routes only read
the request and page the lists; the access rules and the PowerDNS calls are here.
"""

from typing import Any, Literal

import httpx
from sqlmodel.ext.asyncio.session import AsyncSession

from app.exceptions import InvalidInputError, NotFoundError, PermissionDeniedError
from app.models.user import User
from app.schemas.pdns import ZoneCreate
from app.services import admin_service
from app.services.audit_service import AuditLogger
from app.services.pdns_service import pdns_api_error, pdns_request
from app.services.zone_access_service import (
    ROLE_LEVELS,
    check_zone_id,
    ensure_no_foreign_parent_zone,
    forget_zone,
)

SERVER = "/servers/localhost"

CatalogKind = Literal["Producer", "Consumer"]

# Name of each kind in the audit log and in the error messages.
_RESOURCE: dict[CatalogKind, str] = {"Producer": "catalogue", "Consumer": "consumer"}
_NOT_FOUND: dict[CatalogKind, str] = {
    "Producer": "Zone catalogue not found",
    "Consumer": "Consumer catalog zone not found",
}


async def _visible_to(db: AsyncSession, user: User, zones: list[Any]) -> list[Any]:
    """Keep the zones of the accounts the user belongs to (every zone for a super admin)."""
    if user.is_admin:
        return zones
    accounts = await admin_service.get_user_account_names(db, user.id)  # type: ignore[arg-type]
    return [z for z in zones if (z.get("account") or "") in accounts]


async def _get_zone(zone_id: str) -> dict[str, Any]:
    """Return a zone of PowerDNS, or the PowerDNS error (404 when it does not exist)."""
    check_zone_id(zone_id)
    try:
        zone: dict[str, Any] = await pdns_request("GET", f"{SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        raise pdns_api_error(exc) from exc
    return zone


async def get_catalog(zone_id: str, kind: CatalogKind) -> dict[str, Any]:
    """Return a catalog zone of the given kind; any other zone is not found."""
    zone = await _get_zone(zone_id)
    if zone.get("kind") != kind:
        raise NotFoundError(_NOT_FOUND[kind])
    return zone


async def ensure_account_admin(
    db: AsyncSession,
    user: User,
    account: str,
    audit: AuditLogger,
    action: str,
    resource: str,
    target: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Refuse the operation unless the user administers ``account``.

    Creating, deleting or changing catalog membership is a write on the
    account's zones: like the zone routes, it needs the account admin role.
    """
    if user.is_admin:
        return
    ua = (
        await admin_service.get_user_role_for_account(db, user.id, account)  # type: ignore[arg-type]
        if account
        else None
    )
    if ua is None or ROLE_LEVELS.get(str(ua.role), -1) < ROLE_LEVELS["admin"]:
        detail = "Only administrators of the account can perform this operation"
        await audit.failure(action, resource, target, {**(details or {}), "detail": detail})
        raise PermissionDeniedError(detail)


async def ensure_may_set_consumer(
    user: User,
    kinds: tuple[str | None, ...],
    audit: AuditLogger,
    action: str,
    resource: str,
    target: str,
) -> None:
    """Refuse a write on a consumer catalog unless the user is a super admin.

    PowerDNS creates and deletes the zones that the primary of a consumer lists,
    whatever their name and account. ``kinds`` holds the kind asked for and the
    current one; PowerDNS ignores their case.
    """
    if user.is_admin or not any((kind or "").strip().casefold() == "consumer" for kind in kinds):
        return
    detail = "Only a global administrator can create or change a Consumer catalog zone"
    await audit.failure(action, resource, target, {"detail": detail})
    raise PermissionDeniedError(detail)


async def check_joined_catalog(
    db: AsyncSession, user: User, name: str, audit: AuditLogger, action: str, target: str
) -> str:
    """Return the name of the catalog a zone is written into, or refuse it.

    The ``catalog`` field of a zone adds it to that catalog, like the member
    routes: both need the admin role on the account of the catalog.
    """
    if user.is_admin:
        return name
    catalog = await get_catalog(name, "Producer")
    await ensure_account_admin(
        db,
        user,
        catalog.get("account") or "",
        audit,
        action,
        "zone",
        target,
        {"catalog": name},
    )
    return str(catalog["name"])


async def list_catalogs(db: AsyncSession, user: User, kind: CatalogKind) -> list[Any]:
    """Return the catalog zones of the given kind that the user may see."""
    zones: list[Any] = await pdns_request("GET", f"{SERVER}/zones")
    return await _visible_to(db, user, [z for z in zones if z.get("kind") == kind])


async def list_members(db: AsyncSession, user: User, zone_id: str, kind: CatalogKind) -> list[Any]:
    """Return the zones of a catalog that the user may see."""
    catalog = await get_catalog(zone_id, kind)
    zones: list[Any] = await pdns_request("GET", f"{SERVER}/zones")
    return await _visible_to(db, user, [z for z in zones if z.get("catalog") == catalog["name"]])


async def create_catalog(
    db: AsyncSession, user: User, payload: ZoneCreate, kind: CatalogKind, audit: AuditLogger
) -> dict[str, Any]:
    """Create a catalog zone; a consumer needs a super admin and at least one primary.

    A user who is not a super admin creates it in an account they administer,
    and never under a zone of another account.
    """
    resource = _RESOURCE[kind]
    await ensure_may_set_consumer(user, (kind,), audit, "create", resource, payload.name)
    if not user.is_admin:
        accounts = await admin_service.get_user_account_names(db, user.id)  # type: ignore[arg-type]
        if not payload.account or payload.account not in accounts:
            detail = f"You must specify an account to which you belong to create a {resource}"
            await audit.failure("create", resource, payload.name, {"detail": detail})
            raise PermissionDeniedError(detail)
        await ensure_account_admin(
            db, user, payload.account, audit, "create", resource, payload.name
        )
        await ensure_no_foreign_parent_zone(payload.name, payload.account, audit, resource)
    if kind == "Consumer" and not payload.masters:
        detail = "At least one master server is required for a Consumer catalog zone"
        await audit.failure("create", resource, payload.name, {"detail": detail})
        raise InvalidInputError(detail)
    data = payload.model_dump(exclude_none=True)
    data["kind"] = kind
    if payload.catalog:
        data["catalog"] = await check_joined_catalog(
            db, user, payload.catalog, audit, "create", payload.name
        )
    if kind == "Consumer":
        data.pop("nameservers", None)
    if not data["name"].endswith("."):
        data["name"] += "."
    try:
        result: dict[str, Any] = await pdns_request("POST", f"{SERVER}/zones", json=data)
    except httpx.HTTPStatusError as exc:
        error = pdns_api_error(exc)
        await audit.failure("create", resource, data["name"], {"detail": error.detail})
        raise error from exc
    await forget_zone(db, result)
    await audit.success("create", resource, data["name"])
    return result


async def delete_catalog(
    db: AsyncSession, user: User, zone_id: str, kind: CatalogKind, audit: AuditLogger
) -> None:
    """Delete a catalog zone; needs the account admin role."""
    resource = _RESOURCE[kind]
    zone = await get_catalog(zone_id, kind)
    await ensure_account_admin(
        db, user, zone.get("account") or "", audit, "delete", resource, zone_id
    )
    try:
        await pdns_request("DELETE", f"{SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        error = pdns_api_error(exc)
        await audit.failure("delete", resource, zone_id, {"detail": error.detail})
        raise error from exc
    await forget_zone(db, zone)
    await audit.success("delete", resource, zone_id)


async def set_membership(
    db: AsyncSession,
    user: User,
    zone_id: str,
    member_zone_id: str,
    audit: AuditLogger,
    *,
    member: bool,
) -> None:
    """Put a zone in a producer catalog, or take it out of it.

    Both need the account admin role on the zone. Adding also needs it on the
    catalog: the catalog is served to the secondaries of its own account, so
    only its administrators may put a zone in it.
    """
    action = "add_member" if member else "remove_member"
    details = {"member": member_zone_id}
    catalog = await get_catalog(zone_id, "Producer")
    zone = await _get_zone(member_zone_id)
    await ensure_account_admin(
        db, user, zone.get("account") or "", audit, action, "catalogue", zone_id, details
    )
    if member:
        await ensure_account_admin(
            db, user, catalog.get("account") or "", audit, action, "catalogue", zone_id, details
        )
    try:
        await pdns_request(
            "PUT",
            f"{SERVER}/zones/{member_zone_id}",
            json={
                "name": zone["name"],
                "kind": zone["kind"],
                "account": zone.get("account") or "",
                "masters": zone.get("masters") or [],
                "catalog": catalog["name"] if member else "",
            },
        )
    except httpx.HTTPStatusError as exc:
        error = pdns_api_error(exc)
        await audit.failure(action, "catalogue", zone_id, {**details, "detail": error.detail})
        raise error from exc
    await audit.success(action, "catalogue", zone_id, details)
