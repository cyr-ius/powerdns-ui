"""Security middlewares: HTTP security headers and rate limiting."""

import logging
import time
from collections.abc import Callable

from fastapi import HTTPException, Request, status
from sqlalchemy import case, delete
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.sql.expression import Executable
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.client_ip import get_client_ip
from app.config import settings
from app.cookies import request_is_https
from app.database import async_session
from app.models.rate_limit import RateLimitCounter

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware:
    """Add security headers to every HTTP response (pure ASGI middleware)."""

    # Build CSP once at class level — one directive per list entry, auditable.
    _CSP_DIRECTIVES: list[str] = [
        "default-src 'self'",
        # The production build emits no inline script (critical CSS inlining is
        # disabled in angular.json), so scripts are restricted to our origin.
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",  # style attributes, Angular component styles
        "img-src 'self' data:",  # the icons of Bootstrap are data: URLs
        "font-src 'self'",  # Bootstrap Icons, bundled
        "connect-src 'self'",  # the update check goes through the backend
        "worker-src 'self'",  # Angular Service Worker (PWA)
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",  # replaces X-Frame-Options
    ]
    _CSP: str = "; ".join(_CSP_DIRECTIVES) + ";"

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the ASGI application."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Add the security headers to every HTTP response."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        # Browsers ignore HSTS received over plain HTTP (RFC 6797 §8.1).
        https = request_is_https(Request(scope))

        async def send_with_headers(message: Message) -> None:
            """Add the headers when the response starts."""
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
                headers["Permissions-Policy"] = (
                    "camera=(), microphone=(), geolocation=(), payment=()"
                )
                if https:
                    headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
                headers["Content-Security-Policy"] = self._CSP
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodySizeLimitMiddleware:
    """Refuse with 413 a request body over the limit, before it is kept in memory.

    Starlette sets no limit and FastAPI reads the body before it checks the user:
    without this, anyone can fill the memory. Only the zone file import, whose file
    goes to the disk, takes more. Pure ASGI middleware.
    """

    # The default limit of the PowerDNS API (webserver-max-bodysize): it would
    # refuse a larger change anyway.
    MAX_BYTES = 2 * 1024 * 1024
    _DETAIL = "Request body too large"

    def __init__(self, app: ASGIApp, *, import_max_bytes: int) -> None:
        """Wrap the ASGI application; ``import_max_bytes`` bounds the zone file import."""
        self.app = app
        self._import_max_bytes = import_max_bytes

    def _limit(self, path: str) -> int:
        """Return the largest body accepted on a path."""
        is_import = path.startswith("/api/zones/") and path.endswith("/import")
        return self._import_max_bytes if is_import else self.MAX_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check the declared length, then count what is received."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        limit = self._limit(request.url.path)
        declared = request.headers.get("content-length", "")
        if declared.isdecimal() and int(declared) > limit:
            response = JSONResponse(
                {"detail": self._DETAIL}, status_code=status.HTTP_413_CONTENT_TOO_LARGE
            )
            await response(scope, receive, send)
            return
        received = 0

        async def bounded_receive() -> Message:
            """Pass the body on, until it goes over the limit."""
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, self._DETAIL)
            return message

        await self.app(scope, bounded_receive, send)


class DatabaseRateLimiter:
    """Fixed-window rate limiter whose counters live in the database.

    The counters are shared by every Uvicorn worker (and every instance using the
    same database), so a budget holds whatever the number of processes. Each key
    keeps one row: its window start and its hits. A hit is recorded by a single
    atomic upsert, which starts a new window once the stored one is over.
    Expired rows are swept at most once per interval and per process.
    """

    _CLEANUP_INTERVAL_S: float = 300.0

    def __init__(self, session_factory: Callable[[], AsyncSession] | None = None) -> None:
        """Use the application sessions unless another factory is given (tests)."""
        self._session_factory = session_factory or async_session
        self._last_cleanup = 0.0
        # Longest window seen: a row is only swept once it cannot be live anymore.
        self._max_window = 0

    def _upsert(self, dialect: str, key: str, window_start: int) -> Executable:
        """Return the statement that records one hit for ``key`` in its window."""
        table = RateLimitCounter.__table__  # type: ignore[attr-defined]
        values = {"key": key, "window_start": window_start, "hits": 1}
        # Same window: one more hit; a new window: start over at 1. ``hits`` is
        # assigned first because MySQL evaluates the assignments in order.
        hits = case((table.c.window_start == window_start, table.c.hits + 1), else_=1)
        if dialect == "mysql":
            stmt = mysql_insert(table).values(**values)
            return stmt.on_duplicate_key_update([("hits", hits), ("window_start", window_start)])
        insert = sqlite_insert if dialect == "sqlite" else postgresql_insert
        return (
            insert(table)
            .values(**values)
            .on_conflict_do_update(
                index_elements=[table.c.key],
                set_={"hits": hits, "window_start": window_start},
            )
        )

    async def check(self, key: str, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        """Record a hit for ``key`` and report whether it is allowed.

        Returns ``(allowed, retry_after)`` where ``retry_after`` is the whole
        number of seconds until the current window ends (``0`` when allowed).
        """
        now = time.time()
        window_start = int(now // window_seconds) * window_seconds
        self._max_window = max(self._max_window, window_seconds)
        async with self._session_factory() as session:
            dialect = session.bind.dialect.name
            await session.exec(self._upsert(dialect, key, window_start))
            row = await session.get(RateLimitCounter, key, populate_existing=True)
            await self._sweep(session, now)
            await session.commit()
        hits = row.hits if row is not None else 1
        if hits > max_requests:
            return False, max(int(window_start + window_seconds - now) + 1, 1)
        return True, 0

    async def _sweep(self, session: AsyncSession, now: float) -> None:
        """Delete the rows of the windows that are over, at most once per interval."""
        if now - self._last_cleanup < self._CLEANUP_INTERVAL_S:
            return
        self._last_cleanup = now
        boundary = int(now) - self._max_window
        await session.exec(
            delete(RateLimitCounter).where(
                RateLimitCounter.window_start < boundary  # type: ignore[arg-type]
            )
        )


class RateLimitMiddleware:
    """Per-client-IP rate limiting, with counters shared through the database.

    Only ``/api/*`` routes are throttled (the SPA's static assets and the health
    probe are exempt so orchestration is never blocked). Every request is keyed
    by the real client IP (resolved through the trusted-proxy chain, so the real
    caller is used even behind a reverse proxy). A stricter, separate budget is
    applied to the login endpoint to slow credential brute-forcing. Blocked
    requests are answered with 429 before reaching any route. The counters live
    in the database, so the budgets hold with several Uvicorn workers.
    Pure ASGI middleware.
    """

    _EXEMPT_PATHS: frozenset[str] = frozenset({"/api/health"})

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_requests: int,
        window_seconds: int,
        login_max_attempts: int,
        login_window_seconds: int,
        login_path: str,
        limiter: DatabaseRateLimiter | None = None,
    ) -> None:
        """Wrap the ASGI application with the given budgets."""
        self.app = app
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._login_max_attempts = login_max_attempts
        self._login_window_seconds = login_window_seconds
        self._login_path = login_path
        # Counters keyed by "<budget>:<ip>"; the global and login budgets live
        # in the same table under distinct prefixes.
        self._limiter = limiter or DatabaseRateLimiter()
        if not settings.trusted_proxies:
            logger.warning(
                "Rate limiting is enabled but no trusted_proxies are configured. "
                "Behind a reverse proxy every request will share the proxy IP as "
                "the key, and the session cookie is not marked Secure. "
                "Set TRUSTED_PROXIES so that its X-Forwarded-* headers are used."
            )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Refuse with 429 a client over its budget; the login has its own, stricter one."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        path = request.url.path
        if not path.startswith("/api/") or path in self._EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        ip = get_client_ip(request) or "unknown"
        bucket = "global"
        allowed, retry_after = await self._limiter.check(
            f"ip:{ip}", self._max_requests, self._window_seconds
        )
        if allowed and request.method == "POST" and path == self._login_path:
            bucket = "login"
            allowed, retry_after = await self._limiter.check(
                f"login:{ip}", self._login_max_attempts, self._login_window_seconds
            )

        if not allowed:
            logger.warning("Rate limit exceeded: ip=%s path=%r bucket=%s", ip, path, bucket)
            response = JSONResponse(
                {"detail": "Too many attempts. Please try again later."},
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
