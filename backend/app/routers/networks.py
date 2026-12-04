"""Network routes (super admins only): the networks mapped to views."""

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response

from app.dependencies import (
    AuditLoggerDep,
    CurrentAdmin,
    SessionDep,
    get_current_admin,
)
from app.pagination import Page, paginate, text_of
from app.schemas.pdns import Network, NetworkAssign
from app.services.pdns_service import pdns_error_detail, pdns_request

router = APIRouter(prefix="/api/networks", dependencies=[Depends(get_current_admin)])

_SERVER = "/servers/localhost"


def _pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="Network not found")
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


@router.get("", response_model=list[Network])
async def list_networks(page: Page, response: Response) -> list[Any]:
    """List the networks and their view; paginated with offset, limit and q."""
    try:
        result: Any = await pdns_request("GET", f"{_SERVER}/networks")
        networks: list[Any] = result.get("networks", result) if isinstance(result, dict) else result
        return paginate(
            networks,
            page,
            response,
            lambda n: str(n.get("network") or ""),
            {"network": text_of("network"), "view": text_of("view")},
        )
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.put("/{ip}/{prefixlen}", status_code=204)
async def assign_network_view(
    ip: str,
    prefixlen: int,
    payload: NetworkAssign,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Map a network to a view."""
    try:
        await pdns_request(
            "PUT",
            f"{_SERVER}/networks/{ip}/{prefixlen}",
            json=payload.model_dump(),
        )
        await audit.success(
            "assign",
            "network",
            f"{ip}/{prefixlen}",
            {"view": payload.model_dump().get("view")},
        )
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("assign", "network", f"{ip}/{prefixlen}", {"detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/{ip}/{prefixlen}", status_code=204)
async def delete_network(
    ip: str,
    prefixlen: int,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Remove the view of a network."""
    try:
        await pdns_request("DELETE", f"{_SERVER}/networks/{ip}/{prefixlen}")
        await audit.success("delete", "network", f"{ip}/{prefixlen}")
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("delete", "network", f"{ip}/{prefixlen}", {"detail": http_exc.detail})
        raise http_exc from exc
