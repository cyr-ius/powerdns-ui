"""Server routes: accounts, server info and configuration, search, statistics, cache."""

from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import (
    AuditLoggerDep,
    CurrentUser,
    SessionDep,
    get_authorized_user,
)
from app.routers.zones.access import require_zone_role
from app.schemas.pdns import (
    CacheFlushResult,
    ConfigSetting,
    SearchResult,
    ServerInfo,
    ServerStatus,
    StatisticItem,
)
from app.services import admin_service, audit_service, pdns_service
from app.services.pdns_service import pdns_error_detail, pdns_request

router = APIRouter(prefix="/api", dependencies=[Depends(get_authorized_user)])

_SERVER = "/servers/localhost"


def _pdns_error(exc: httpx.HTTPStatusError) -> HTTPException:
    """Turn a PowerDNS error into an HTTP error for the client."""
    return HTTPException(status_code=exc.response.status_code, detail=pdns_error_detail(exc))


# ── Accounts ─────────────────────────────────────────────────────────────────


@router.get("/accounts", response_model=list[str])
async def list_accounts(
    current_user: CurrentUser,
    db: SessionDep,
) -> list[str]:
    """List the account names the user may assign zones to."""
    if current_user.is_admin:
        accounts = await admin_service.list_accounts(db)
        return [a["name"] for a in accounts]
    return await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]


# ── Server info ───────────────────────────────────────────────────────────────


@router.get("/server", response_model=ServerInfo)
async def get_server_info() -> dict[str, Any]:
    """Return the description of the PowerDNS server."""
    try:
        return await pdns_request("GET", _SERVER)  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise _pdns_error(exc) from exc


@router.get("/server/status", response_model=ServerStatus)
async def get_server_status(
    current_user: CurrentUser,
) -> dict[str, Any]:
    """Return whether the PowerDNS API answers, its version and, for admins, its URL.

    Admins also get the security advisory of PowerDNS when it asks for an upgrade:
    it tells that the server is vulnerable, so it is kept for those who can act on it.
    """
    server_status = await pdns_service.get_server_status()
    server_status["url"] = pdns_service.public_api_url() if current_user.is_admin else None
    server_status["security"] = (
        await audit_service.get_pdns_security()
        if current_user.is_admin and server_status["connected"]
        else None
    )
    return server_status


# ── Config ────────────────────────────────────────────────────────────────────


@router.get("/config", response_model=list[ConfigSetting])
async def get_config(
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> list[Any]:
    """Return the PowerDNS configuration (super admins only)."""
    if not current_user.is_admin:
        await audit.failure(
            "read",
            "server_config",
            details={"detail": "Access restricted to administrators"},
        )
        raise HTTPException(status_code=403, detail="Access restricted to administrators")
    try:
        return await pdns_request("GET", f"{_SERVER}/config")  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        raise _pdns_error(exc) from exc


# ── Search ────────────────────────────────────────────────────────────────────


@router.get("/search", response_model=list[SearchResult])
async def search_data(
    current_user: CurrentUser,
    db: SessionDep,
    q: Annotated[
        str, Query(min_length=1, max_length=255, description="Search term (supports * and ?)")
    ],
    max: Annotated[int, Query(ge=1, le=500)] = 100,
    object_type: Annotated[
        str | None, Query(max_length=16, description="Filter: all | zone | record | comment")
    ] = "all",
) -> list[Any]:
    """Search zones, records and comments, in the zones the user may see."""
    params: dict[str, Any] = {"q": q, "max": max}
    if object_type and object_type != "all":
        params["object_type"] = object_type
    try:
        results: list[Any] = await pdns_request("GET", f"{_SERVER}/search-data", params=params)
        if current_user.is_admin:
            return results
        # PowerDNS searches every zone: keep only the zones of the user's accounts.
        zones: list[Any] = await pdns_request("GET", f"{_SERVER}/zones")
    except httpx.HTTPStatusError as exc:
        raise _pdns_error(exc) from exc
    user_accounts = await admin_service.get_user_account_names(db, current_user.id)  # type: ignore[arg-type]
    zone_ids = {z.get("id") for z in zones if (z.get("account") or "") in user_accounts}
    return [r for r in results if r.get("zone_id") in zone_ids]


# ── Statistics ────────────────────────────────────────────────────────────────


@router.get("/statistics", response_model=list[StatisticItem])
async def get_statistics(
    current_user: CurrentUser,
    statistic: Annotated[
        str | None,
        Query(
            max_length=255,
            description="Specific statistic name (e.g. 'recursor') or leave empty for all",
        ),
    ] = None,
    includerings: Annotated[
        bool, Query(description="Include Ring items (super administrators only)")
    ] = False,
) -> list[Any]:
    """Return the statistics of the PowerDNS server.

    The rings list the names queried and the addresses of the clients, in every
    zone: they are kept for the super administrators.
    """
    if includerings and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to administrators",
        )
    params: dict[str, Any] = {"includerings": str(includerings).lower()}
    if statistic:
        params["statistic"] = statistic
    try:
        return await pdns_request("GET", f"{_SERVER}/statistics", params=params)  # type: ignore[no-any-return]
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 422:
            raise HTTPException(status_code=422, detail=f"Unknown statistic: {statistic}") from exc
        raise _pdns_error(exc) from exc


# ── Cache ─────────────────────────────────────────────────────────────────────


@router.put("/cache/flush", response_model=CacheFlushResult)
async def flush_cache(
    domain: Annotated[
        str, Query(min_length=1, max_length=255, description="Domain name to flush from cache")
    ],
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Flush the PowerDNS cache of a domain.

    A super administrator may flush any name. Anyone else needs the admin role
    on the zone itself, whose name ``domain`` must then be.
    """
    # The canonical name (final dot) is both the one checked and the one flushed.
    domain = domain.rstrip(".") + "."
    if not current_user.is_admin:
        await require_zone_role(domain, current_user, db, audit, "flush_cache", "admin")
    try:
        result: dict[str, Any] = await pdns_request(
            "PUT", f"{_SERVER}/cache/flush", params={"domain": domain}
        )
        await audit.success("flush_cache", "server", domain)
        return result
    except httpx.HTTPStatusError as exc:
        http_exc = _pdns_error(exc)
        await audit.failure("flush_cache", "server", domain, {"detail": http_exc.detail})
        raise http_exc from exc
