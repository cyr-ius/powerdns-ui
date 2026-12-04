"""Autoprimary routes (super admins only): the primaries allowed to provision zones."""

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
from app.schemas.pdns import Autoprimary, AutoprimaryCreate
from app.services.pdns_service import pdns_error_detail, pdns_request

router = APIRouter(prefix="/api/autoprimaries", dependencies=[Depends(get_current_admin)])

_SERVER = "/servers/localhost"


def _pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="Autoprimary not found")
    if exc.response.status_code == 409:
        return HTTPException(status_code=409, detail="This autoprimary already exists")
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


@router.get("", response_model=list[Autoprimary])
async def list_autoprimaries(page: Page, response: Response) -> list[Any]:
    """List the autoprimaries, by name server; paginated with offset, limit and q."""
    try:
        primaries: list[Any] = await pdns_request("GET", f"{_SERVER}/autoprimaries")
        return paginate(
            primaries,
            page,
            response,
            lambda a: f"{a.get('nameserver') or ''} {a.get('ip') or ''}",
            {
                "ip": text_of("ip"),
                "nameserver": text_of("nameserver"),
                "account": text_of("account"),
            },
        )
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.post("", status_code=201)
async def create_autoprimary(
    payload: AutoprimaryCreate,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Add an autoprimary."""
    try:
        await pdns_request(
            "POST",
            f"{_SERVER}/autoprimaries",
            json=payload.model_dump(exclude_none=True),
        )
        await audit.success("create", "autoprimary", f"{payload.ip}/{payload.nameserver}")
        return {}
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure(
            "create",
            "autoprimary",
            f"{payload.ip}/{payload.nameserver}",
            {"detail": http_exc.detail},
        )
        raise http_exc from exc


@router.delete("/{ip}/{nameserver}", status_code=204)
async def delete_autoprimary(
    ip: str,
    nameserver: str,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Remove an autoprimary."""
    try:
        await pdns_request("DELETE", f"{_SERVER}/autoprimaries/{ip}/{nameserver}")
        await audit.success("delete", "autoprimary", f"{ip}/{nameserver}")
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure(
            "delete", "autoprimary", f"{ip}/{nameserver}", {"detail": http_exc.detail}
        )
        raise http_exc from exc
