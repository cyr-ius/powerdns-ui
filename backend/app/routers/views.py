"""View routes (super admins only): the zones served in each view."""

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response

from app.dependencies import (
    AuditLoggerDep,
    CurrentAdmin,
    SessionDep,
    get_current_admin,
)
from app.pagination import Page, paginate
from app.schemas.pdns import ViewZoneAdd
from app.services.pdns_service import pdns_request

router = APIRouter(prefix="/api/views", dependencies=[Depends(get_current_admin)])

_SERVER = "/servers/localhost"


def _pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="View not found")
    if exc.response.status_code == 409:
        return HTTPException(status_code=409, detail="This zone is already in the view")
    try:
        detail = exc.response.json().get("error", str(exc))
    except Exception:
        detail = str(exc)
    return HTTPException(status_code=exc.response.status_code, detail=detail)


@router.get("", response_model=list[str])
async def list_views(page: Page, response: Response) -> list[Any]:
    """List the views; paginated with offset, limit and q."""
    try:
        result: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/views")
        views: list[Any] = result.get("views", [])
        return paginate(views, page, response, str)
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.get("/{view}", response_model=list[str])
async def get_view_zones(view: str, page: Page, response: Response) -> list[Any]:
    """List the zones of a view; paginated with offset, limit and q."""
    try:
        result: dict[str, Any] = await pdns_request("GET", f"{_SERVER}/views/{view}")
        zones: list[Any] = result.get("zones", [])
        return paginate(zones, page, response, str)
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.post("/{view}", status_code=204)
async def add_zone_to_view(
    view: str,
    payload: ViewZoneAdd,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Add a zone to a view."""
    zone = payload.name if payload.name.endswith(".") else payload.name + "."
    pdns_name = f"{zone}.{view}"
    try:
        await pdns_request(
            "POST",
            f"{_SERVER}/views/{view}",
            json={"name": pdns_name},
        )
        await audit.success("add_zone", "view", view, {"zone": zone})
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("add_zone", "view", view, {"zone": zone, "detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/{view}/{zone_id}", status_code=204)
async def remove_zone_from_view(
    view: str,
    zone_id: str,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Remove a zone from a view."""
    try:
        await pdns_request("DELETE", f"{_SERVER}/views/{view}/{zone_id}")
        await audit.success("remove_zone", "view", view, {"zone": zone_id})
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure(
            "remove_zone", "view", view, {"zone": zone_id, "detail": http_exc.detail}
        )
        raise http_exc from exc
