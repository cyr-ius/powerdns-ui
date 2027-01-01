"""Personal access token routes."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.dependencies import (
    AuditLoggerDep,
    CurrentUser,
    SessionDep,
    get_authorized_user,
    get_current_admin,
    require_tokens_enabled,
    user_from_session_cookie,
)
from app.schemas.token import (
    TokenAdminResponse,
    TokenCreate,
    TokenCreated,
    TokenResponse,
    TokenUpdate,
)
from app.services import token_service

router = APIRouter(
    prefix="/api/tokens",
    tags=["tokens"],
    dependencies=[Depends(get_authorized_user), Depends(require_tokens_enabled)],
)


@router.get("", response_model=list[TokenResponse])
async def list_tokens(
    current_user: CurrentUser,
    db: SessionDep,
) -> list[dict[str, Any]]:
    """List the current user's personal access tokens."""
    tokens = await token_service.list_tokens(db, current_user.id)  # type: ignore[arg-type]
    return [token_service.token_to_response(t) for t in tokens]


@router.get(
    "/all",
    response_model=list[TokenAdminResponse],
    dependencies=[Depends(get_current_admin)],
)
async def list_all_tokens(db: SessionDep) -> list[dict[str, Any]]:
    """List every token with its owner (super admins only)."""
    rows = await token_service.list_all_tokens(db)
    return [
        {**token_service.token_to_response(token), "username": username, "user_id": uid}
        for token, username, uid in rows
    ]


@router.post("", response_model=TokenCreated, status_code=201)
async def create_token(
    payload: TokenCreate,
    request: Request,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Create a personal access token for the current user.

    The secret is only returned here: only its hash is kept. It needs the session of
    the browser: a stolen token could otherwise outlive its expiry and its revocation.
    """
    if await user_from_session_cookie(db, request) is None:
        detail = "An access token cannot create another one: sign in to the interface"
        await audit.failure("create", "token", payload.name, {"detail": detail})
        raise HTTPException(status_code=403, detail=detail)
    token, raw = await token_service.create_token(
        db,
        current_user.id,  # type: ignore[arg-type]
        payload.name,
        payload.comment,
        payload.duration_days,
    )
    await audit.success("create", "token", payload.name)
    return {**token_service.token_to_response(token), "token": raw}


@router.patch("/{token_id}", response_model=TokenResponse)
async def update_token(
    token_id: int,
    payload: TokenUpdate,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> dict[str, Any]:
    """Change the comment of a token of the user."""
    updated = await token_service.update_token(
        db,
        token_id,
        current_user.id,  # type: ignore[arg-type]
        payload.comment,
    )
    if updated is None:
        await audit.failure("update", "token", str(token_id), {"detail": "Jeton introuvable"})
        raise HTTPException(status_code=404, detail="Jeton introuvable")
    await audit.success("update", "token", updated.name)
    return token_service.token_to_response(updated)


@router.delete("/{token_id}", status_code=204)
async def delete_token(
    token_id: int,
    current_user: CurrentUser,
    db: SessionDep,
    audit: AuditLoggerDep,
) -> None:
    """Revoke a token of the user; a super admin may revoke any token."""
    if current_user.is_admin:
        deleted = await token_service.delete_token_any(db, token_id)
    else:
        deleted = await token_service.delete_token(
            db,
            token_id,
            current_user.id,  # type: ignore[arg-type]
        )
    if not deleted:
        await audit.failure("delete", "token", str(token_id), {"detail": "Jeton introuvable"})
        raise HTTPException(status_code=404, detail="Jeton introuvable")
    await audit.success("delete", "token", str(token_id))
