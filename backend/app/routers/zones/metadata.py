"""Zone metadata, reserved to the zone administrators."""

from typing import Any

import httpx
from fastapi import APIRouter, Depends

from app.dependencies import AuditLoggerDep
from app.routers.zones.access import SERVER, audited, pdns_error_handler, zone_access
from app.schemas.pdns import Metadata
from app.services.pdns_service import pdns_request

router = APIRouter()


@router.get(
    "/{zone_id}/metadata",
    response_model=list[Metadata],
    dependencies=[Depends(zone_access("admin"))],
)
async def list_metadata(zone_id: str) -> list[Any]:
    """List the metadata of a zone."""
    try:
        return await pdns_request("GET", f"{SERVER}/zones/{zone_id}/metadata")  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc


@router.post(
    "/{zone_id}/metadata",
    response_model=Metadata,
    status_code=201,
    dependencies=[Depends(zone_access("admin", "create", "metadata"))],
)
async def create_metadata(zone_id: str, payload: Metadata, audit: AuditLoggerDep) -> dict[str, Any]:
    """Add values to a kind of metadata of a zone."""
    async with audited(audit, "create", "metadata", zone_id, {"kind": payload.kind}):
        return await pdns_request(  # type: ignore[no-any-return]
            "POST", f"{SERVER}/zones/{zone_id}/metadata", json=payload.model_dump()
        )


@router.get(
    "/{zone_id}/metadata/{kind}",
    response_model=Metadata,
    dependencies=[Depends(zone_access("admin"))],
)
async def get_metadata(zone_id: str, kind: str) -> dict[str, Any]:
    """Return one kind of metadata of a zone."""
    try:
        return await pdns_request("GET", f"{SERVER}/zones/{zone_id}/metadata/{kind}")  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc


@router.put(
    "/{zone_id}/metadata/{kind}",
    response_model=Metadata,
    dependencies=[Depends(zone_access("admin", "update", "metadata"))],
)
async def replace_metadata(
    zone_id: str, kind: str, payload: Metadata, audit: AuditLoggerDep
) -> dict[str, Any]:
    """Replace the values of one kind of metadata of a zone."""
    async with audited(audit, "update", "metadata", zone_id, {"kind": kind}):
        return await pdns_request(  # type: ignore[no-any-return]
            "PUT",
            f"{SERVER}/zones/{zone_id}/metadata/{kind}",
            json=payload.model_dump(),
        )


@router.delete(
    "/{zone_id}/metadata/{kind}",
    status_code=204,
    dependencies=[Depends(zone_access("admin", "delete", "metadata"))],
)
async def delete_metadata(zone_id: str, kind: str, audit: AuditLoggerDep) -> None:
    """Delete one kind of metadata of a zone."""
    async with audited(audit, "delete", "metadata", zone_id, {"kind": kind}):
        await pdns_request("DELETE", f"{SERVER}/zones/{zone_id}/metadata/{kind}")
