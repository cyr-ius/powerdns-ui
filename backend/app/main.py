"""
Powerdns UI - FastAPI Backend
Copyright (C) 2021-2024  Cyr-ius (github.com/cyr-ius)
"""

import fcntl
import logging
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import async_session, init_db
from app.exceptions import AppError, app_error_handler, unexpected_error_handler
from app.routers import (
    acme,
    acme_keys,
    admin,
    audit,
    auth,
    autoprimaries,
    catalogues,
    health,
    networks,
    server,
    tokens,
    tsigkeys,
    views,
    zones,
)
from app.routers.acme import router_api as acme_api_router
from app.routers.zones.operations import MAX_ZONE_FILE_SIZE
from app.security import (
    BodySizeLimitMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.services import pdns_service
from app.services.auth_service import create_user, get_user_by_username
from app.utils import resolve_safe_path

logger = logging.getLogger(__name__)


@contextmanager
def startup_lock() -> Iterator[None]:
    """Serialize the one-time initialization between the Uvicorn workers.

    Every worker runs the lifespan: without this lock they race to create the
    schema and the initial admin account on the first start.
    """
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        lock_file = open(settings.data_dir / ".startup.lock", "a")
    except OSError:
        logger.warning("Cannot create the startup lock in %s", settings.data_dir)
        yield
        return
    with lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize the database and open the PowerDNS client, then close it at shutdown."""
    with startup_lock():
        await _initialize()
    await pdns_service.open_client()
    try:
        yield
    finally:
        await pdns_service.close_client()


async def _initialize() -> None:
    """Create or migrate the schema and the initial admin account."""
    await init_db()
    async with async_session() as db:
        admin_user = await get_user_by_username(db, settings.admin_username)
        if not admin_user:
            # Created without a password: never generated here, so that it never
            # reaches the logs. The operator sets it with the CLI, then must
            # change it at the first login.
            await create_user(
                db,
                username=settings.admin_username,
                is_admin=True,
                must_change_password=True,
            )
            logger.warning(
                "Initial admin account %s created without a password. Set one with: "
                "python -m app.cli reset-password %s",
                settings.admin_username,
                settings.admin_username,
            )
        elif admin_user.is_oidc and not admin_user.is_admin:
            # The provider may let its users choose their name.
            logger.error(
                "%s is an SSO account: not promoted to super administrator. "
                "Set ADMIN_USERNAME to the name of a local account.",
                settings.admin_username,
            )
        elif not admin_user.is_admin:
            admin_user.is_admin = True
            db.add(admin_user)
            await db.commit()
            logger.info(
                "Admin account promoted to super administrator : %s",
                settings.admin_username,
            )


app = FastAPI(
    title="PowerDNS UI",
    description="API for PowerDNS management",
    lifespan=lifespan,
    version=settings.app_version,
    openapi_url="/api/openapi.json" if settings.swagger_enabled else None,
    docs_url=None,
    redoc_url=None,
)

# ── Error handlers ───────────────────────────────────────────────────────────
app.add_exception_handler(AppError, app_error_handler)
# Never send a traceback or an exception message to the client.
app.add_exception_handler(Exception, unexpected_error_handler)

# ── Middleware ───────────────────────────────────────────────────────────────
# The margin holds the multipart headers around the zone file.
app.add_middleware(BodySizeLimitMiddleware, import_max_bytes=MAX_ZONE_FILE_SIZE + 64 * 1024)
app.add_middleware(SecurityHeadersMiddleware)
if settings.rate_limit_enabled:
    # Added last → outermost: throttled requests are rejected before any work.
    app.add_middleware(
        RateLimitMiddleware,
        max_requests=settings.rate_limit_max_requests,
        window_seconds=settings.rate_limit_window_seconds,
        login_max_attempts=settings.rate_limit_login_max_attempts,
        login_window_seconds=settings.rate_limit_login_window_seconds,
        login_path=settings.rate_limit_login_path,
    )

# ── API routers ───────────────────────────────────────────────────────────────
app.include_router(acme.router)
app.include_router(acme_api_router)
app.include_router(acme_keys.router)
app.include_router(tokens.router)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(audit.router)
app.include_router(zones.router)
app.include_router(catalogues.router)
app.include_router(tsigkeys.router)
app.include_router(server.router)
app.include_router(autoprimaries.router)
app.include_router(networks.router)
app.include_router(views.router)

# ── Self-hosted static assets (Swagger UI, no Internet dependency) ─────────────
static_dir = Path(__file__).resolve().parent / "static"
app.mount("/api/static", StaticFiles(directory=static_dir), name="static")


@app.get("/api/docs", include_in_schema=False)
async def swagger_ui() -> HTMLResponse:
    """Serve Swagger UI from the bundled files, when SWAGGER_ENABLED is set."""
    if not settings.swagger_enabled:
        raise HTTPException(status_code=404, detail="Not Found")
    return get_swagger_ui_html(
        openapi_url="/api/openapi.json",
        title=f"{app.title} - Swagger UI",
        swagger_js_url="/api/static/swagger/swagger-ui-bundle.js",
        swagger_css_url="/api/static/swagger/swagger-ui.css",
        swagger_favicon_url="/favicon.ico",
    )


# ── Serve Angular SPA (must be last) ─────────────────────────────────────────
# Resolved once at module load — avoids repeated filesystem calls per request.
_FRONTEND_DIST = (Path(__file__).resolve().parents[2] / "frontend").resolve()
_FRONTEND_INDEX = _FRONTEND_DIST / "index.html"
# Bundles named with a content hash by Angular (outputHashing), e.g. main-B5zA5YFy.js.
_HASHED_ASSET = re.compile(r"-[A-Za-z0-9_-]{8}\.(?:js|css)$")
# Unhashed files (index.html, i18n/*.json...) keep their URL across releases: the
# browser must revalidate them (ETag), or it mixes a new bundle with stale translations.
_NO_CACHE = {"Cache-Control": "no-cache"}
_IMMUTABLE = {"Cache-Control": "public, max-age=31536000, immutable"}


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str) -> FileResponse:
    """
    Serve Angular static files with path traversal protection.

    Requests for existing static assets (JS, CSS, images) are served directly.
    All other paths fall back to index.html to support client-side SPA routing.
    Unknown or unsafe paths also fall back to index.html rather than 404-ing,
    letting the Angular router handle the error page.
    """
    if not _FRONTEND_INDEX.is_file():
        logger.error("SPA index.html not found at %s", _FRONTEND_INDEX)
        raise HTTPException(status_code=503, detail="Frontend not available.")

    safe = resolve_safe_path(full_path, _FRONTEND_DIST)
    if safe is not None:
        headers = _IMMUTABLE if _HASHED_ASSET.search(safe.name) else _NO_CACHE
        return FileResponse(safe, headers=headers)

    # SPA fallback: Angular router handles unknown client-side routes.
    return FileResponse(_FRONTEND_INDEX, headers=_NO_CACHE)
