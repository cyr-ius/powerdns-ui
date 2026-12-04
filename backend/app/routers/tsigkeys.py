"""TSIG key routes (super admins only)."""

from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response

from app.dependencies import (
    AuditLoggerDep,
    CurrentAdmin,
    SessionDep,
    get_current_admin,
)
from app.pagination import Page, by_name, paginate, text_of
from app.schemas.pdns import TsigKey, TsigKeyCreate, TsigKeyUpdate
from app.services.pdns_service import pdns_error_detail, pdns_request

router = APIRouter(prefix="/api/tsigkeys", dependencies=[Depends(get_current_admin)])

_SERVER = "/servers/localhost"


def _pdns_error_handler(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    if exc.response.status_code == 404:
        return HTTPException(status_code=404, detail="TSIG key not found")
    if exc.response.status_code == 409:
        return HTTPException(status_code=409, detail="A key with this name already exists")
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


@router.get("", response_model=list[TsigKey])
async def list_tsigkeys(page: Page, response: Response) -> list[Any]:
    """List the TSIG keys; paginated with offset, limit and q."""
    try:
        keys: list[Any] = await pdns_request("GET", f"{_SERVER}/tsigkeys")
        return paginate(
            keys,
            page,
            response,
            by_name,
            {"name": text_of("name"), "algorithm": text_of("algorithm"), "id": text_of("id")},
        )
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.post("", response_model=TsigKey, status_code=201)
async def create_tsigkey(
    payload: TsigKeyCreate,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a TSIG key; PowerDNS generates the secret when none is given."""
    try:
        result: dict[str, Any] = await pdns_request(
            "POST", f"{_SERVER}/tsigkeys", json=payload.model_dump(exclude_none=True)
        )
        await audit.success("create", "tsig_key", payload.name)
        return result
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("create", "tsig_key", payload.name, {"detail": http_exc.detail})
        raise http_exc from exc


@router.get("/{tsigkey_id}", response_model=TsigKey)
async def get_tsigkey(tsigkey_id: str) -> dict[str, Any]:
    """Return a TSIG key with its secret."""
    try:
        return await pdns_request("GET", f"{_SERVER}/tsigkeys/{tsigkey_id}")  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise _pdns_error_handler(exc) from exc


@router.put("/{tsigkey_id}", response_model=TsigKey)
async def update_tsigkey(
    tsigkey_id: str,
    payload: TsigKeyUpdate,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Rename a TSIG key, or change its algorithm or secret."""
    try:
        result: dict[str, Any] = await pdns_request(
            "PUT",
            f"{_SERVER}/tsigkeys/{tsigkey_id}",
            json=payload.model_dump(exclude_none=True),
        )
        await audit.success("update", "tsig_key", tsigkey_id)
        return result
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("update", "tsig_key", tsigkey_id, {"detail": http_exc.detail})
        raise http_exc from exc


@router.delete("/{tsigkey_id}", status_code=204)
async def delete_tsigkey(
    tsigkey_id: str,
    current_admin: CurrentAdmin,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Delete a TSIG key."""
    try:
        await pdns_request("DELETE", f"{_SERVER}/tsigkeys/{tsigkey_id}")
        await audit.success("delete", "tsig_key", tsigkey_id)
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error_handler(exc)
        await audit.failure("delete", "tsig_key", tsigkey_id, {"detail": http_exc.detail})
        raise http_exc from exc
