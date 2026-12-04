"""Catalog zone routes: producer catalogs, their members, and consumer zones.

The access rules and the PowerDNS calls are in app.services.catalogue_service.
"""

from typing import Any

from fastapi import APIRouter, Response

from app.dependencies import AuditLoggerDep, CurrentUser, SessionDep
from app.pagination import Page, SortValue, by_name, paginate, text_of
from app.schemas.pdns import Zone, ZoneCreate, ZoneDetail
from app.services import catalogue_service

router = APIRouter(prefix="/api/catalogues")


def _masters_of(zone: dict[str, Any]) -> SortValue:
    """Return the primaries of a zone as one text, the sort key of that column."""
    return ",".join(str(m) for m in zone.get("masters") or []).lower()


# Columns the lists of member zones can be sorted by.
_MEMBER_SORT_KEYS = {"name": text_of("name"), "kind": text_of("kind"), "masters": _masters_of}


# ── Catalogues ────────────────────────────────────────────────────────────────


@router.get("", response_model=list[Zone])
async def list_catalogues(
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the producer catalogs the user may see; paginated with offset, limit and q."""
    catalogs = await catalogue_service.list_catalogs(db, current_user, "Producer")
    return paginate(catalogs, page, response, by_name)


@router.post("", response_model=ZoneDetail, status_code=201)
async def create_catalogue(
    payload: ZoneCreate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a producer catalog zone."""
    return await catalogue_service.create_catalog(db, current_user, payload, "Producer", audit)


@router.delete("/{zone_id}", status_code=204)
async def delete_catalogue(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Delete a producer catalog; needs the account admin role."""
    await catalogue_service.delete_catalog(db, current_user, zone_id, "Producer", audit)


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
    members = await catalogue_service.list_members(db, current_user, zone_id, "Producer")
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
    await catalogue_service.set_membership(
        db, current_user, zone_id, member_zone_id, audit, member=True
    )


@router.delete("/{zone_id}/members/{member_zone_id}", status_code=204)
async def remove_member(
    zone_id: str,
    member_zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Remove a zone from its catalog; needs the account admin role on it."""
    await catalogue_service.set_membership(
        db, current_user, zone_id, member_zone_id, audit, member=False
    )


# ── Consumers ─────────────────────────────────────────────────────────────────


@router.get("/consumers", response_model=list[Zone])
async def list_consumers(
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the consumer catalog zones the user may see; paginated with offset, limit and q."""
    consumers = await catalogue_service.list_catalogs(db, current_user, "Consumer")
    return paginate(consumers, page, response, by_name)


@router.post("/consumers", response_model=ZoneDetail, status_code=201)
async def create_consumer(
    payload: ZoneCreate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a consumer catalog zone; at least one primary is required."""
    return await catalogue_service.create_catalog(db, current_user, payload, "Consumer", audit)


@router.delete("/consumers/{zone_id}", status_code=204)
async def delete_consumer(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Delete a consumer catalog zone; needs the account admin role."""
    await catalogue_service.delete_catalog(db, current_user, zone_id, "Consumer", audit)


@router.get("/consumers/{zone_id}/members", response_model=list[Zone])
async def list_consumer_members(
    zone_id: str,
    current_user: CurrentUser,
    db: SessionDep,
    page: Page,
    response: Response,
) -> list[Any]:
    """List the zones provisioned by a consumer catalog; paginated with offset, limit and q."""
    members = await catalogue_service.list_members(db, current_user, zone_id, "Consumer")
    return paginate(members, page, response, by_name, _MEMBER_SORT_KEYS)
