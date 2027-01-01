"""Zone CRUD, records and allowed record types."""

from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.dependencies import (
    AuditLoggerDep,
    CurrentUser,
    SessionDep,
)
from app.pagination import Page, by_name, number_of, paginate, text_of
from app.routers.zones.access import SERVER, ZoneAccess, pdns_error_handler, zone_access
from app.schemas.admin import (
    UserBasicResponse,
    ZoneRecordTypesResponse,
    ZoneRecordTypesUpdate,
)
from app.schemas.pdns import PatchRRsets, Zone, ZoneCreate, ZoneDetail, ZoneUpdate
from app.services import acme_service, admin_service, catalogue_service, record_type_service
from app.services.pdns_service import pdns_request
from app.services.zone_access_service import (
    ROLE_LEVELS,
    ensure_no_foreign_parent_zone,
    forget_zone,
)

router = APIRouter()

# Columns the zone list can be sorted by.
_ZONE_SORT_KEYS = {
    "name": text_of("name"),
    "kind": text_of("kind"),
    "serial": number_of("serial"),
    "dnssec": number_of("dnssec"),
}


# ── Users (basic, for zone member management) ─────────────────────────────────
# Declared before the /{zone_id} routes, which would otherwise match "/users".


@router.get("/users", response_model=list[UserBasicResponse])
async def list_users_basic(
    current_user: CurrentUser,
    db: SessionDep,
) -> list[Any]:
    """List the active users, for the member pickers of the account admins."""
    if not current_user.is_admin and not await admin_service.user_is_account_admin(
        db,
        current_user.id,  # type: ignore[arg-type]
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to the administrators of an account",
        )
    return await admin_service.list_users_basic(db)


# ── Zones ─────────────────────────────────────────────────────────────────────


@router.get("", response_model=list[Zone])
async def list_zones(
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the zones the user may see, by name; paginated with offset, limit and q."""
    zones: list[Any] = await pdns_request("GET", f"{SERVER}/zones")
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        zones = [z for z in zones if (z.get("account") or "") in user_accounts]
    return paginate(zones, page, response, by_name, _ZONE_SORT_KEYS)


@router.post("", response_model=ZoneDetail, status_code=201)
async def create_zone(
    payload: ZoneCreate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a zone in one of the user's accounts."""
    if not current_user.is_admin:
        user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
        if not payload.account or payload.account not in user_accounts:
            await audit.failure(
                "create",
                "zone",
                payload.name,
                {"detail": "You must specify an account to which you belong"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You must specify an account to which you belong",
            )
        # Non-admin creating a zone must be at least admin of that account
        ua = await admin_service.get_user_role_for_account(
            db,
            current_user.id,  # type: ignore[arg-type]
            payload.account,
        )
        if ua is None or ROLE_LEVELS.get(str(ua.role), -1) < ROLE_LEVELS["admin"]:
            await audit.failure(
                "create",
                "zone",
                payload.name,
                {"detail": "Only administrators of an account can create zones"},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators of an account can create zones",
            )
        await ensure_no_foreign_parent_zone(payload.name, payload.account, audit, "zone")
    data = payload.model_dump(exclude_none=True)
    if not data["name"].endswith("."):
        data["name"] += "."
    if payload.catalog:
        data["catalog"] = await catalogue_service.check_joined_catalog(
            db, current_user, payload.catalog, audit, "create", payload.name
        )
    zone: dict[str, Any] = await pdns_request("POST", f"{SERVER}/zones", json=data)
    await forget_zone(db, zone)
    await audit.success("create", "zone", data["name"])
    return zone


@router.get("/{zone_id}", response_model=ZoneDetail)
async def get_zone(access: Annotated[ZoneAccess, Depends(zone_access())]) -> dict[str, Any]:
    """Return a zone with its RRsets."""
    return access.zone


@router.put("/{zone_id}", status_code=204)
async def update_zone(
    zone_id: str,
    payload: ZoneUpdate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
    access: Annotated[ZoneAccess, Depends(zone_access("admin", "update"))],
) -> None:
    """Update a zone; only a super admin may change its account, which revokes its ACME keys."""
    # Prevent non-global-admins from changing the account field. The check only
    # triggers when the account is explicitly provided (model_fields_set), so a
    # per-account admin saving other settings without touching `account` is not
    # wrongly rejected, while any explicit change — including to null — is denied.
    if (
        not current_user.is_admin
        and "account" in payload.model_fields_set
        and payload.account != access.zone.get("account")
    ):
        await audit.failure(
            "update",
            "zone",
            zone_id,
            {"detail": "Only a global administrator can modify the account associated with a zone"},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=("Only a global administrator can modify the account associated with a zone"),
        )
    data = payload.model_dump(exclude_none=True)
    if payload.catalog and payload.catalog != access.zone.get("catalog"):
        data["catalog"] = await catalogue_service.check_joined_catalog(
            db, current_user, payload.catalog, audit, "update", zone_id
        )
    try:
        await pdns_request("PUT", f"{SERVER}/zones/{zone_id}", json=data)
        account = access.zone.get("account") or ""
        if data.get("account", account) != account:
            # The former account must not keep writing in the zone of the new one.
            await acme_service.revoke_zone_keys(db, access.zone["name"])
        await audit.success("update", "zone", zone_id)
    except httpx.HTTPStatusError as exc:
        http_exc = pdns_error_handler(exc)
        await audit.failure("update", "zone", zone_id, {"detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/{zone_id}", status_code=204)
async def delete_zone(
    zone_id: str,
    db: SessionDep,
    audit: AuditLoggerDep,
    access: Annotated[ZoneAccess, Depends(zone_access("admin", "delete"))],
) -> None:
    """Delete a zone, its ACME keys and its list of record types."""
    try:
        await pdns_request("DELETE", f"{SERVER}/zones/{zone_id}")
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc
    await forget_zone(db, access.zone)
    await audit.success("delete", "zone", zone_id)


# ── Records ───────────────────────────────────────────────────────────────────


@router.patch("/{zone_id}/rrsets", status_code=204)
async def patch_rrsets(
    zone_id: str,
    payload: PatchRRsets,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
    access: Annotated[ZoneAccess, Depends(zone_access("manager", "update_records"))],
) -> None:
    """Change the RRsets of a zone; outside the allowed types only deletions pass."""
    if not current_user.is_admin:
        # The allowed types (LUA included) are a rule, not just a UI hint:
        # only deletions may touch a type the zone does not allow.
        written = {c.type for c in payload.rrsets if c.changetype.upper() != "DELETE"}
        refused = await record_type_service.refused_record_types(db, access.zone["id"], written)
        if refused:
            detail = f"Record type not allowed in this zone: {', '.join(refused)}"
            await audit.failure("update_records", "zone", zone_id, {"detail": detail})
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
    try:
        await pdns_request("PATCH", f"{SERVER}/zones/{zone_id}", json=payload.model_dump())
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc
    await audit.success("update_records", "zone", zone_id)


# ── Zone Record Types ─────────────────────────────────────────────────────────


@router.get("/{zone_id}/record-types", response_model=ZoneRecordTypesResponse)
async def get_zone_record_types(
    db: SessionDep,
    access: Annotated[ZoneAccess, Depends(zone_access("viewer"))],
) -> ZoneRecordTypesResponse:
    """Return the record types allowed on a zone: its own, or the enabled global ones."""
    types, is_custom = await record_type_service.get_zone_record_types(db, access.zone["id"])
    return ZoneRecordTypesResponse(types=types, is_custom=is_custom)


@router.put("/{zone_id}/record-types", response_model=ZoneRecordTypesResponse)
async def set_zone_record_types(
    zone_id: str,
    payload: ZoneRecordTypesUpdate,
    db: SessionDep,
    audit: AuditLoggerDep,
    access: Annotated[ZoneAccess, Depends(zone_access("admin", "update", "zone_record_types"))],
) -> ZoneRecordTypesResponse:
    """Set the record types allowed on a zone."""
    types, is_custom = await record_type_service.set_zone_record_types(
        db, access.zone["id"], payload.types
    )
    await audit.success("update", "zone_record_types", zone_id, {"types": payload.types})
    return ZoneRecordTypesResponse(types=types, is_custom=is_custom)
