"""Catalog zone routes: producer catalogs, their members, and consumer zones."""

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Response, status
from sqlmodel.ext.asyncio.session import AsyncSession

from app.dependencies import (
    AuditLoggerDep,
    CurrentUser,
    SessionDep,
)
from app.models.user import User
from app.pagination import Page, SortValue, by_name, paginate, text_of
from app.routers.zones.access import ROLE_LEVELS, ensure_no_foreign_parent_zone
from app.schemas.pdns import Zone, ZoneCreate, ZoneDetail
from app.services import admin_service
from app.services.audit_service import AuditLogger
from app.services.pdns_service import pdns_error_detail, pdns_request

router = APIRouter(prefix="/api/catalogues")

_SERVER = "/servers/localhost"


def _masters_of(zone: dict[str, Any]) -> SortValue:
    """Return the primaries of a zone as one text, the sort key of that column."""
    return ",".join(str(m) for m in zone.get("masters") or []).lower()


# Columns the lists of member zones can be sorted by.
_MEMBER_SORT_KEYS = {"name": text_of("name"), "kind": text_of("kind"), "masters": _masters_of}


def _pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="Resource not found")
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


async def _get_catalog_zone(zone_id: str) -> dict[str, Any]:
    """Return a producer catalog zone, or 404."""
    try:
        zone: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc
    if zone.get("kind") != "Producer":
        raise HTTPException(status_code=404, detail="Zone catalogue not found")
    return zone


async def _ensure_account_admin(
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
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


# ── Catalogues ────────────────────────────────────────────────────────────────


@router.get("", response_model=list[Zone])
async def list_catalogues(
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the producer catalogs the user may see; paginated with offset, limit and q."""
    zones: list[Any] = await pdns_request("GET", f"{_SERVER}/zones")
    catalogs = [z for z in zones if z.get("kind") == "Producer"]
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        catalogs = [z for z in catalogs if (z.get("account") or "") in user_accounts]
    return paginate(catalogs, page, response, by_name)


@router.post("", response_model=ZoneDetail, status_code=201)
async def create_catalogue(
    payload: ZoneCreate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a producer catalog zone."""
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        if not payload.account or payload.account not in user_accounts:
            await audit.failure(
                "create",
                "catalogue",
                payload.name,
                {"detail": "You must specify an account to which you belong to create a catalogue"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=("You must specify an account to which you belong to create a catalogue"),
            )
        await _ensure_account_admin(
            db,
            current_user,
            payload.account,
            audit,
            "create",
            "catalogue",
            payload.name,
        )
        await ensure_no_foreign_parent_zone(payload.name, payload.account, audit, "catalogue")
    data = payload.model_dump(exclude_none=True)
    data["kind"] = "Producer"
    if not data["name"].endswith("."):
        data["name"] += "."
    try:
        result: dict[str, Any] = await pdns_request("POST", f"{_SERVER}/zones", json=data)
        await audit.success("create", "catalogue", data["name"])
        return result
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("create", "catalogue", data["name"], {"detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/{zone_id}", status_code=204)
async def delete_catalogue(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Delete a producer catalog; needs the account admin role."""
    zone = await _get_catalog_zone(zone_id)
    await _ensure_account_admin(
        db,
        current_user,
        zone.get("account") or "",
        audit,
        "delete",
        "catalogue",
        zone_id,
    )
    try:
        await pdns_request("DELETE", f"{_SERVER}/zones/{zone_id}")
        await audit.success("delete", "catalogue", zone_id)
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("delete", "catalogue", zone_id, {"detail": http_exc.detail})
        raise http_exc from exc


# ── Members ───────────────────────────────────────────────────────────────────


@router.get("/{zone_id}/members", response_model=list[Zone])
async def list_members(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the member zones of a producer catalog; paginated with offset, limit and q."""
    catalog = await _get_catalog_zone(zone_id)
    catalog_name: str = catalog["name"]
    zones: list[Any] = await pdns_request("GET", f"{_SERVER}/zones")
    members = [z for z in zones if z.get("catalog") == catalog_name]
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        members = [z for z in members if (z.get("account") or "") in user_accounts]
    return paginate(members, page, response, by_name, _MEMBER_SORT_KEYS)


@router.post("/{zone_id}/members/{member_zone_id}", status_code=204)
async def add_member(
    zone_id: str,
    member_zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Add a zone to a catalog; needs the account admin role on both."""
    catalog = await _get_catalog_zone(zone_id)
    try:
        member: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/zones/{member_zone_id}")
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc
    await _ensure_account_admin(
        db,
        current_user,
        member.get("account") or "",
        audit,
        "add_member",
        "catalogue",
        zone_id,
        {"member": member_zone_id},
    )
    # The catalog is served to the secondaries of its own account: only its
    # administrators may put a zone in it.
    await _ensure_account_admin(
        db,
        current_user,
        catalog.get("account") or "",
        audit,
        "add_member",
        "catalogue",
        zone_id,
        {"member": member_zone_id},
    )
    try:
        await pdns_request(
            "PUT",
            f"{_SERVER}/zones/{member_zone_id}",
            json={
                "name": member["name"],
                "kind": member["kind"],
                "account": member.get("account") or "",
                "masters": member.get("masters") or [],
                "catalog": catalog["name"],
            },
        )
        await audit.success("add_member", "catalogue", zone_id, {"member": member_zone_id})
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure(
            "add_member",
            "catalogue",
            zone_id,
            {"member": member_zone_id, "detail": http_exc.detail},
        )
        raise http_exc from exc


@router.delete("/{zone_id}/members/{member_zone_id}", status_code=204)
async def remove_member(
    zone_id: str,
    member_zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Remove a zone from its catalog; needs the account admin role on it."""
    await _get_catalog_zone(zone_id)
    try:
        member: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/zones/{member_zone_id}")
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc
    await _ensure_account_admin(
        db,
        current_user,
        member.get("account") or "",
        audit,
        "remove_member",
        "catalogue",
        zone_id,
        {"member": member_zone_id},
    )
    try:
        await pdns_request(
            "PUT",
            f"{_SERVER}/zones/{member_zone_id}",
            json={
                "name": member["name"],
                "kind": member["kind"],
                "account": member.get("account") or "",
                "masters": member.get("masters") or [],
                "catalog": "",
            },
        )
        await audit.success("remove_member", "catalogue", zone_id, {"member": member_zone_id})
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure(
            "remove_member",
            "catalogue",
            zone_id,
            {"member": member_zone_id, "detail": http_exc.detail},
        )
        raise http_exc from exc


# ── Consumers ─────────────────────────────────────────────────────────────────


async def _get_consumer_zone(zone_id: str) -> dict[str, Any]:
    """Return a consumer catalog zone, or 404."""
    try:
        zone: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc
    if zone.get("kind") != "Consumer":
        raise HTTPException(status_code=404, detail="Consumer catalog zone not found")
    return zone


@router.get("/consumers", response_model=list[Zone])
async def list_consumers(
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the consumer catalog zones the user may see; paginated with offset, limit and q."""
    zones: list[Any] = await pdns_request("GET", f"{_SERVER}/zones")
    consumers = [z for z in zones if z.get("kind") == "Consumer"]
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        consumers = [z for z in consumers if (z.get("account") or "") in user_accounts]
    return paginate(consumers, page, response, by_name)


@router.post("/consumers", response_model=ZoneDetail, status_code=201)
async def create_consumer(
    payload: ZoneCreate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a consumer catalog zone; at least one primary is required."""
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        if not payload.account or payload.account not in user_accounts:
            await audit.failure(
                "create",
                "consumer",
                payload.name,
                {"detail": "You must specify an account to which you belong to create a consumer"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=("You must specify an account to which you belong to create a consumer"),
            )
        await _ensure_account_admin(
            db, current_user, payload.account, audit, "create", "consumer", payload.name
        )
        await ensure_no_foreign_parent_zone(payload.name, payload.account, audit, "consumer")
    if not payload.masters:
        await audit.failure(
            "create",
            "consumer",
            payload.name,
            {"detail": "At least one master server is required for a Consumer catalog zone"},
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one master server is required for a Consumer catalog zone",
        )
    data = payload.model_dump(exclude_none=True)
    data["kind"] = "Consumer"
    data.pop("nameservers", None)
    if not data["name"].endswith("."):
        data["name"] += "."
    try:
        result: dict[str, Any] = await pdns_request("POST", f"{_SERVER}/zones", json=data)
        await audit.success("create", "consumer", data["name"])
        return result
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("create", "consumer", data["name"], {"detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/consumers/{zone_id}", status_code=204)
async def delete_consumer(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Delete a consumer catalog zone; needs the account admin role."""
    zone = await _get_consumer_zone(zone_id)
    await _ensure_account_admin(
        db,
        current_user,
        zone.get("account") or "",
        audit,
        "delete",
        "consumer",
        zone_id,
    )
    try:
        await pdns_request("DELETE", f"{_SERVER}/zones/{zone_id}")
        await audit.success("delete", "consumer", zone_id)
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("delete", "consumer", zone_id, {"detail": http_exc.detail})
        raise http_exc from exc


@router.get("/consumers/{zone_id}/members", response_model=list[Zone])
async def list_consumer_members(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the zones provisioned by a consumer catalog; paginated with offset, limit and q."""
    consumer = await _get_consumer_zone(zone_id)
    consumer_name: str = consumer["name"]
    zones: list[Any] = await pdns_request("GET", f"{_SERVER}/zones")
    members = [z for z in zones if z.get("catalog") == consumer_name]
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        members = [z for z in members if (z.get("account") or "") in user_accounts]
    return paginate(members, page, response, by_name, _MEMBER_SORT_KEYS)
