"""FastAPI dependencies: database session, current user, audit logger, password policy."""

from datetime import UTC, datetime
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel.ext.asyncio.session import AsyncSession

from app.client_ip import get_client_ip
from app.config import settings
from app.database import get_db
from app.models.user import User
from app.services import token_service
from app.services.audit_service import AuditLogger
from app.services.auth_service import BCRYPT_MAX_BYTES

SessionDep = Annotated[AsyncSession, Depends(get_db)]

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="PersonalAccessToken",
    description="Personal access token (PAT) sent as 'Authorization: Bearer <token>'",
)


def _naive_utc(value: datetime) -> datetime:
    """Return a UTC datetime without its time zone (SQLite drops it)."""
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


async def _user_from_pat(db: AsyncSession, raw_token: str) -> User | None:
    """Return the active owner of a personal access token, if the token is valid."""
    token = await token_service.verify_token(db, raw_token)
    if token is None:
        return None
    user = await db.get(User, token.user_id)
    if user is None or not user.is_active:
        return None
    # A token older than its user belonged to a deleted user whose id was reused.
    if _naive_utc(token.created_at) < _naive_utc(user.created_at):
        return None
    return user


def require_tokens_enabled() -> None:
    """Guard for the PAT management endpoints when API_KEYS_ENABLED=false."""
    if not settings.api_keys_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Personal access tokens are disabled",
        )


async def user_from_session_cookie(db: AsyncSession, request: Request) -> User | None:
    """Resolve the browser session, or None when it is missing/expired/invalid.

    Browser sessions carry the JWT in the HttpOnly auth cookie set at login. It
    is never exposed to JavaScript, so there is no header-based variant.
    """
    token = request.cookies.get(settings.auth_cookie_name)
    if not token:
        return None
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
        )
    except jwt.PyJWTError:
        return None
    user_id = payload.get("uid")
    version = payload.get("ver")
    if not isinstance(user_id, int) or not isinstance(version, int):
        return None
    user = await db.get(User, user_id)
    if (
        user is None
        or not user.is_active
        or user.username != payload.get("sub")
        # Logout, password change and deactivation bump the version.
        or user.token_version != version
    ):
        return None
    return user


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer_scheme)],
    db: SessionDep,
) -> User:
    """Return the user of the session cookie, or of a personal access token; else 401."""
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
    )

    user = await user_from_session_cookie(db, request)
    if user is not None:
        return user

    # Fall back to a personal access token sent as "Authorization: Bearer <token>".
    if settings.api_keys_enabled and credentials is not None:
        user = await _user_from_pat(db, credentials.credentials)
        if user is not None:
            return user

    raise exc


# The only routes open to a user who must change their password.
PASSWORD_CHANGE_PATHS = frozenset({"/api/auth/me", "/api/auth/change-password"})


async def get_authorized_user(
    request: Request, user: Annotated[User, Depends(get_current_user)]
) -> User:
    """Return the current user; 403 while they must change their password."""
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_PATHS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password change required",
        )
    return user


CurrentUser = Annotated[User, Depends(get_authorized_user)]


async def get_current_admin(
    request: Request, current_user: CurrentUser, audit: AuditLoggerDep
) -> User:
    """Return the current user if they are a super admin; else 403.

    A refused change is audited. A refused read is not: the interface itself asks
    for some lists that only a super admin gets.
    """
    if not current_user.is_admin:
        if request.method != "GET":
            await audit.failure(
                "access", "admin_api", request.url.path[:255], {"method": request.method}
            )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to administrators",
        )
    return current_user


PASSWORD_MIN_LENGTH = 12
PASSWORD_POLICY = (
    f"The password must contain at least {PASSWORD_MIN_LENGTH} characters "
    f"(at most {BCRYPT_MAX_BYTES} bytes), "
    "a lowercase letter, an uppercase letter, a digit and a symbol."
)


def password_meets_policy(password: str) -> bool:
    """Tell whether a password follows the password policy."""
    return (
        len(password) >= PASSWORD_MIN_LENGTH
        and len(password.encode()) <= BCRYPT_MAX_BYTES
        and any(c.islower() for c in password)
        and any(c.isupper() for c in password)
        and any(c.isdigit() for c in password)
        and any(not c.isalnum() for c in password)
    )


async def ensure_password_policy(
    audit: AuditLogger, action: str, username: str, password: str
) -> None:
    """Reject a password that breaks the policy, after auditing the attempt.

    Checked in the route rather than in the request schema: a schema rejection
    happens before the route runs, so the attempt would not be audited.
    """
    if password_meets_policy(password):
        return
    await audit.failure(action, "user", username, {"detail": PASSWORD_POLICY})
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=PASSWORD_POLICY)


def get_audit_logger(
    request: Request,
    db: SessionDep,
    current_user: CurrentUser,
) -> AuditLogger:
    """Return an audit logger bound to the current user and client address."""
    return AuditLogger(db, current_user.username, current_user.id, get_client_ip(request))


CurrentAdmin = Annotated[User, Depends(get_current_admin)]
AuditLoggerDep = Annotated[AuditLogger, Depends(get_audit_logger)]
