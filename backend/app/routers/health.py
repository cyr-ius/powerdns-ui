"""Health probe, without authentication, and application metadata."""

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.config import DOCUMENTATION_URL, GITHUB_REPOSITORY, settings
from app.dependencies import CurrentUser, get_current_user
from app.schemas.auth import UpdateCheck
from app.services import update_service

router = APIRouter()


@router.get("/api/health")
async def health_check(request: Request) -> dict[str, str]:
    """Liveness probe, exempt from rate limiting and authentication: no version."""
    return {
        "status": "healthy",
        "app": request.app.title,
    }


@router.get("/api/info", dependencies=[Depends(get_current_user)])
async def info(request: Request) -> dict[str, Any]:
    """Application metadata shown by the interface.

    Authenticated: the exact version would help to target a vulnerable instance.
    """
    return {
        "version": request.app.version,
        "github": f"https://github.com/{GITHUB_REPOSITORY}",
        "github_repository": GITHUB_REPOSITORY,
        "issues_url": f"https://github.com/{GITHUB_REPOSITORY}/issues/new",
        "swagger_enabled": settings.swagger_enabled,
        "docs_url": "/api/docs" if settings.swagger_enabled else None,
        "health_url": "/api/health",
        "api_keys_enabled": settings.api_keys_enabled,
        "documentation_url": DOCUMENTATION_URL,
        "update_check_enabled": settings.update_check_enabled,
    }


@router.get("/api/update-check", response_model=UpdateCheck)
async def update_check(_: CurrentUser) -> UpdateCheck:
    """Return the latest release on GitHub, unless UPDATE_CHECK_ENABLED is false.

    Authenticated: the server must not relay calls to GitHub for anyone.
    """
    if not settings.update_check_enabled:
        return UpdateCheck(enabled=False)
    release = await update_service.latest_release()
    if release is None:
        return UpdateCheck(enabled=True)
    return UpdateCheck(enabled=True, latest_version=release.version, url=release.url)
