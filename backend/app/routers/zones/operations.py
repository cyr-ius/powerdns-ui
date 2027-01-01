"""Zone operations: notify, AXFR, rectify, import and export."""

from typing import Annotated, Any

import dns.exception
import httpx
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from fastapi.concurrency import run_in_threadpool

from app.dependencies import AuditLoggerDep, CurrentUser, SessionDep
from app.routers.zones.access import (
    SERVER,
    ZoneAccess,
    audited,
    pdns_error_handler,
    zone_access,
)
from app.services import record_type_service, zone_file_service
from app.services.pdns_service import pdns_request, pdns_request_text

router = APIRouter()

# Largest zone file accepted by the import, in bytes.
MAX_ZONE_FILE_SIZE = 10 * 1024 * 1024


@router.put(
    "/{zone_id}/notify", status_code=200, dependencies=[Depends(zone_access("admin", "notify"))]
)
async def notify_slaves(zone_id: str, audit: AuditLoggerDep) -> dict[str, Any]:
    """Send a NOTIFY to the secondaries of a zone."""
    async with audited(audit, "notify", "zone", zone_id):
        return await pdns_request("PUT", f"{SERVER}/zones/{zone_id}/notify")  # type: ignore[no-any-return]


@router.put(
    "/{zone_id}/axfr-retrieve",
    status_code=200,
    dependencies=[Depends(zone_access("admin", "axfr_retrieve"))],
)
async def axfr_retrieve(zone_id: str, audit: AuditLoggerDep) -> dict[str, Any]:
    """Retrieve a secondary zone from its primary now."""
    async with audited(audit, "axfr_retrieve", "zone", zone_id):
        return await pdns_request("PUT", f"{SERVER}/zones/{zone_id}/axfr-retrieve")  # type: ignore[no-any-return]


@router.put(
    "/{zone_id}/rectify", status_code=200, dependencies=[Depends(zone_access("admin", "rectify"))]
)
async def rectify_zone(zone_id: str, audit: AuditLoggerDep) -> dict[str, Any]:
    """Rectify a DNSSEC zone (ordering and auth fields)."""
    async with audited(audit, "rectify", "zone", zone_id):
        return await pdns_request("PUT", f"{SERVER}/zones/{zone_id}/rectify")  # type: ignore[no-any-return]


@router.post("/{zone_id}/import", status_code=204)
async def import_zone(
    zone_id: str,
    file: UploadFile,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
    access: Annotated[ZoneAccess, Depends(zone_access("admin", "import"))],
) -> None:
    """Replace the records of a zone from an uploaded zone file (bounded size).

    The record types allowed on the zone apply, as for a change of its records.
    """
    # Read one byte past the limit to tell a full file from a truncated one.
    raw = await file.read(MAX_ZONE_FILE_SIZE + 1)
    if len(raw) > MAX_ZONE_FILE_SIZE:
        detail = f"Zone file larger than {MAX_ZONE_FILE_SIZE // (1024 * 1024)} MiB"
        await audit.failure("import", "zone", zone_id, {"detail": detail})
        raise HTTPException(status_code=413, detail=detail)
    try:
        content = raw.decode("utf-8")
        # In a thread: parsing a large file takes seconds.
        imported_rrsets = await run_in_threadpool(
            zone_file_service.parse_zone_file, zone_id, content
        )
    except (UnicodeDecodeError, dns.exception.DNSException) as exc:
        # The message describes the uploaded file (line, record), not the server.
        await audit.failure("import", "zone", zone_id, {"detail": f"Invalid zone file: {exc}"})
        raise HTTPException(status_code=422, detail=f"Invalid zone file: {exc}") from exc
    if not current_user.is_admin:
        refused = await record_type_service.refused_record_types(
            db, access.zone["id"], zone_file_service.written_types(imported_rrsets)
        )
        if refused:
            detail = f"Record type not allowed in this zone: {', '.join(refused)}"
            await audit.failure("import", "zone", zone_id, {"detail": detail})
            raise HTTPException(status_code=403, detail=detail)
    try:
        await zone_file_service.replace_zone_records(zone_id, imported_rrsets)
        await audit.success("import", "zone", zone_id)
    except httpx.HTTPStatusError as exc:
        http_exc = pdns_error_handler(exc)
        await audit.failure("import", "zone", zone_id, {"detail": http_exc.detail})
        raise http_exc from exc


@router.get("/{zone_id}/export", dependencies=[Depends(zone_access("viewer"))])
async def export_zone(zone_id: str) -> Response:
    """Download a zone as a zone file."""
    try:
        content = await pdns_request_text("GET", f"{SERVER}/zones/{zone_id}/export")
        filename = zone_id.rstrip(".") + ".zone"
        return Response(
            content=content,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except httpx.HTTPStatusError as exc:
        raise pdns_error_handler(exc) from exc
