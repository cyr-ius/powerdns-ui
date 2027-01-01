"""DNSSEC crypto keys of a zone, reserved to the zone administrators."""

from typing import Any

import httpx
from fastapi import APIRouter, Depends

from app.dependencies import AuditLoggerDep
from app.routers.zones.access import SERVER, audited, pdns_error_handler, zone_access
from app.schemas.pdns import CryptoKey, CryptoKeyCreate, CryptoKeyUpdate
from app.services.pdns_service import pdns_request

router = APIRouter()


@router.get(
    "/{zone_id}/cryptokeys",
    response_model=list[CryptoKey],
    dependencies=[Depends(zone_access("admin"))],
)
async def list_cryptokeys(zone_id: str) -> list[Any]:
    """List the DNSSEC keys of a zone."""
    try:
        return await pdns_request("GET", f"{SERVER}/zones/{zone_id}/cryptokeys")  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc


@router.post(
    "/{zone_id}/cryptokeys",
    response_model=CryptoKey,
    status_code=201,
    dependencies=[Depends(zone_access("admin", "create", "cryptokey"))],
)
async def create_cryptokey(
    zone_id: str, payload: CryptoKeyCreate, audit: AuditLoggerDep
) -> dict[str, Any]:
    """Create or import a DNSSEC key for a zone."""
    async with audited(audit, "create", "cryptokey", zone_id, {"keytype": payload.keytype}):
        return await pdns_request(  # type: ignore[no-any-return]
            "POST",
            f"{SERVER}/zones/{zone_id}/cryptokeys",
            json=payload.model_dump(exclude_none=True),
        )


@router.get(
    "/{zone_id}/cryptokeys/{key_id}",
    response_model=CryptoKey,
    dependencies=[Depends(zone_access("admin"))],
)
async def get_cryptokey(zone_id: str, key_id: int) -> dict[str, Any]:
    """Return a DNSSEC key of a zone."""
    try:
        return await pdns_request(  # type: ignore[no-any-return]
            "GET", f"{SERVER}/zones/{zone_id}/cryptokeys/{key_id}"
        )
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc


@router.put(
    "/{zone_id}/cryptokeys/{key_id}",
    status_code=204,
    dependencies=[Depends(zone_access("admin", "update", "cryptokey"))],
)
async def update_cryptokey(
    zone_id: str, key_id: int, payload: CryptoKeyUpdate, audit: AuditLoggerDep
) -> None:
    """Activate, deactivate, publish or unpublish a DNSSEC key."""
    async with audited(
        audit, "update", "cryptokey", zone_id, {"key_id": key_id, **payload.model_dump()}
    ):
        await pdns_request(
            "PUT",
            f"{SERVER}/zones/{zone_id}/cryptokeys/{key_id}",
            json=payload.model_dump(),
        )


@router.delete(
    "/{zone_id}/cryptokeys/{key_id}",
    status_code=204,
    dependencies=[Depends(zone_access("admin", "delete", "cryptokey"))],
)
async def delete_cryptokey(zone_id: str, key_id: int, audit: AuditLoggerDep) -> None:
    """Delete a DNSSEC key of a zone."""
    async with audited(audit, "delete", "cryptokey", zone_id, {"key_id": key_id}):
        await pdns_request("DELETE", f"{SERVER}/zones/{zone_id}/cryptokeys/{key_id}")
