"""Authentication: passwords, session tokens, users and the OIDC flow."""

import asyncio
import base64
import hashlib
import hmac
import logging
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlencode

import bcrypt
import httpx
import jwt
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings
from app.exceptions import OidcAccountConflictError, OidcError
from app.models.user import User
from app.services.http_limits import request_json

logger = logging.getLogger(__name__)

# Keyed by URL: a worker that did not handle a change of the provider settings
# still has the old entries, but the new URLs miss them.
_oidc_discovery_cache: dict[str, dict[str, Any]] = {}
_oidc_jwks_cache: dict[str, jwt.PyJWKSet] = {}

# Asymmetric algorithms only: a provider's public JWKS can't verify an HMAC.
OIDC_ID_TOKEN_ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512"]
OIDC_ID_TOKEN_ALGORITHMS += ["ES256", "ES384", "ES512", "EdDSA"]
# Outgoing calls to the identity provider never hang a worker.
OIDC_HTTP_TIMEOUT = 10.0
# Largest answer read from the identity provider (discovery, keys, tokens, claims).
OIDC_MAX_RESPONSE_BYTES = 1024 * 1024
OIDC_FLOW_TTL = timedelta(minutes=10)


def clear_oidc_cache() -> None:
    """Forget the cached discovery document and keys of the provider."""
    _oidc_discovery_cache.clear()
    _oidc_jwks_cache.clear()


# bcrypt only hashes the first 72 bytes, and bcrypt >= 5 raises past them.
BCRYPT_MAX_BYTES = 72


def verify_password(plain: str, hashed: str) -> bool:
    """Check a password against its bcrypt hash."""
    encoded = plain.encode()
    if len(encoded) > BCRYPT_MAX_BYTES:
        # No stored password can be that long (see password_meets_policy).
        return False
    return bcrypt.checkpw(encoded, hashed.encode())


def hash_password(password: str) -> str:
    """Return the bcrypt hash of a password; slow: run it in a thread from a coroutine."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


@lru_cache
def _placeholder_hash() -> str:
    """Return the hash checked when there is no password: that of a random one."""
    return hash_password(secrets.token_urlsafe(32))


def create_session_token(user: User) -> str:
    """Issue the session JWT of a user, bound to its current token version."""
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": user.username,
        "uid": user.id,
        "ver": user.token_version,
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=settings.algorithm)


def revoke_sessions(user: User) -> None:
    """Invalidate every session JWT already issued to the user.

    The caller adds the user to the session and commits.
    """
    user.token_version += 1


async def revoke_user_sessions(db: AsyncSession, user: User) -> None:
    """Invalidate every session of the user and save the change."""
    revoke_sessions(user)
    db.add(user)
    await db.commit()


async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
    """Return the user with this name, if any."""
    result = await db.exec(select(User).where(User.username == username))
    return result.first()


async def set_theme(db: AsyncSession, user: User, theme: str) -> None:
    """Remember the interface theme of the user."""
    user.theme = theme
    db.add(user)
    await db.commit()


async def authenticate_user(db: AsyncSession, username: str, password: str) -> User | None:
    """Return the user if the name and password match a local account, even disabled.

    A password is checked for an unknown name too: the time of the answer must not
    tell which accounts exist. bcrypt runs in a thread, since it takes a while.
    """
    user = await get_user_by_username(db, username)
    hashed = user.hashed_password if user else None

    def check() -> bool:
        """Compare the password with the stored hash, or with the placeholder."""
        return verify_password(password, hashed or _placeholder_hash())

    matches = await asyncio.to_thread(check)
    return user if matches and hashed else None


async def create_user(
    db: AsyncSession,
    username: str,
    password: str | None = None,
    email: str | None = None,
    is_oidc: bool = False,
    is_admin: bool = False,
    must_change_password: bool = False,
) -> User:
    """Create a user; an OIDC user has no password."""
    user = User(
        username=username,
        email=email,
        hashed_password=await asyncio.to_thread(hash_password, password) if password else None,
        is_oidc=is_oidc,
        is_admin=is_admin,
        must_change_password=must_change_password,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def get_or_create_oidc_user(
    db: AsyncSession,
    issuer: str,
    subject: str,
    username: str,
    email: str | None,
) -> User:
    """Return the account of an OIDC identity, creating it on first login.

    The identity is the (issuer, subject) pair: preferred_username can change or
    be reassigned at many providers, so it only names a new account.
    """
    result = await db.exec(
        select(User).where(User.oidc_issuer == issuer, User.oidc_subject == subject)
    )
    user = result.first()
    if user is not None:
        return user
    user = await get_user_by_username(db, username)
    if user is not None:
        # Accounts created before the identity was recorded are linked once, on
        # their next login. A local account (e.g. the built-in 'admin') or an
        # account already bound to another identity is never taken over.
        if not user.is_oidc or user.oidc_subject is not None:
            raise OidcAccountConflictError(
                f"Username '{username}' is already used by another account"
            )
        user.oidc_issuer = issuer
        user.oidc_subject = subject
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user
    if username == settings.admin_username:
        # Reserved to the local account that the startup makes super admin.
        raise OidcAccountConflictError(f"Username '{username}' is reserved")
    user = User(
        username=username,
        email=email,
        is_oidc=True,
        oidc_issuer=issuer,
        oidc_subject=subject,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


def _oidc_cfg(override: dict[str, Any] | None) -> dict[str, Any]:
    """Return the OIDC settings given by the caller, or none."""
    return override or {}


_DISCOVERY_PATH = "/.well-known/openid-configuration"


def discovery_document_url(issuer_or_url: str) -> str:
    """Return the discovery document URL of an issuer, or the URL itself when already one."""
    url = issuer_or_url.strip()
    if url.endswith(_DISCOVERY_PATH):
        return url
    return url.rstrip("/") + _DISCOVERY_PATH


async def _get_oidc_discovery(cfg: dict[str, Any]) -> dict[str, Any]:
    """Return the discovery document of the provider, cached after the first call."""
    url = discovery_document_url(cfg["discovery_url"])
    if url not in _oidc_discovery_cache:
        document = await _oidc_json("GET", url)
        if not isinstance(document, dict):
            raise OidcError("Invalid OIDC discovery document")
        # OpenID Connect Discovery 4.3: the tokens are checked against this issuer,
        # so the document must not name another one than the configured one.
        advertised = str(document.get("issuer") or "")
        if advertised.rstrip("/") != url.removesuffix(_DISCOVERY_PATH).rstrip("/"):
            logger.error("OIDC provider %s advertises another issuer: %r", url, advertised)
            raise OidcError("The OIDC provider advertises another issuer than the configured one")
        _oidc_discovery_cache[url] = document
    return _oidc_discovery_cache[url]


async def _oidc_json(method: str, url: str, **kwargs: Any) -> Any:
    """Call the identity provider and return its JSON answer, of bounded size."""
    async with httpx.AsyncClient(timeout=OIDC_HTTP_TIMEOUT) as client:
        return await request_json(client, method, url, OIDC_MAX_RESPONSE_BYTES, **kwargs)


def _pkce_challenge(verifier: str) -> str:
    """Return the S256 PKCE code challenge of a code verifier (RFC 7636)."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


async def start_oidc_flow(
    cfg_override: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Build the authorization URL and the signed flow token of a new login.

    The flow token holds the state, the nonce and the PKCE code verifier. It is
    kept in an HttpOnly cookie of the browser that started the login, so the
    callback is only accepted in that browser (no login CSRF), and it is signed
    so it survives restarts and works across workers.
    """
    cfg = _oidc_cfg(cfg_override)
    discovery = await _get_oidc_discovery(cfg)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    code_verifier = secrets.token_urlsafe(64)
    flow_token = jwt.encode(
        {
            "sub": "oidc_flow",
            "state": state,
            "nonce": nonce,
            "cv": code_verifier,
            "exp": datetime.now(UTC) + OIDC_FLOW_TTL,
        },
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )
    params = {
        "response_type": "code",
        "client_id": cfg["client_id"],
        "redirect_uri": cfg["redirect_uri"],
        "scope": cfg["scopes"],
        "state": state,
        "nonce": nonce,
        "code_challenge": _pkce_challenge(code_verifier),
        "code_challenge_method": "S256",
    }
    return f"{discovery['authorization_endpoint']}?{urlencode(params)}", flow_token


def validate_oidc_flow(flow_token: str | None, state: str) -> tuple[str, str]:
    """Check the callback state against the browser's flow token.

    Returns the expected nonce and the PKCE code verifier.
    """
    if not flow_token:
        raise OidcError("Missing OIDC flow cookie")
    try:
        payload = jwt.decode(
            flow_token, settings.secret_key.get_secret_value(), algorithms=[settings.algorithm]
        )
    except jwt.PyJWTError as exc:
        raise OidcError("Invalid or expired OIDC flow cookie") from exc
    expected = payload.get("state")
    if (
        payload.get("sub") != "oidc_flow"
        or not isinstance(expected, str)
        or not hmac.compare_digest(expected.encode(), state.encode())
    ):
        raise OidcError("OIDC state mismatch")
    return payload["nonce"], payload["cv"]


async def _get_oidc_signing_key(discovery: dict[str, Any], kid: str | None) -> Any:
    """Return the provider's signing key of an id_token, from its JWKS.

    The JWKS is cached and fetched again once when the key is unknown, so a key
    rotation at the provider is picked up.
    """
    jwks_uri: str = discovery["jwks_uri"]
    for refresh in (False, True):
        if refresh or jwks_uri not in _oidc_jwks_cache:
            _oidc_jwks_cache[jwks_uri] = jwt.PyJWKSet.from_dict(await _oidc_json("GET", jwks_uri))
        for key in _oidc_jwks_cache[jwks_uri].keys:
            if key.public_key_use != "enc" and (kid is None or key.key_id == kid):
                return key
    raise OidcError("Unknown OIDC signing key")


async def verify_oidc_id_token(
    id_token: str, nonce: str, cfg_override: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Verify the id_token signature and claims, and return the claims."""
    cfg = _oidc_cfg(cfg_override)
    discovery = await _get_oidc_discovery(cfg)
    try:
        header = jwt.get_unverified_header(id_token)
        key = await _get_oidc_signing_key(discovery, header.get("kid"))
        claims: dict[str, Any] = jwt.decode(
            id_token,
            key,
            algorithms=OIDC_ID_TOKEN_ALGORITHMS,
            audience=cfg["client_id"],
            issuer=discovery["issuer"],
            options={"require": ["iss", "sub", "aud", "exp", "iat"]},
        )
    except (jwt.PyJWTError, httpx.HTTPError) as exc:
        raise OidcError("Invalid OIDC id_token") from exc
    if isinstance(claims["aud"], list) and len(claims["aud"]) > 1:
        if claims.get("azp") != cfg["client_id"]:
            raise OidcError("Invalid OIDC id_token authorized party")
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(
        token_nonce.encode(), nonce.encode()
    ):
        raise OidcError("OIDC nonce mismatch")
    return claims


async def build_oidc_logout_url(
    id_token: str | None, cfg_override: dict[str, Any] | None = None
) -> str | None:
    """Return the provider's RP-initiated logout URL, or None if unavailable.

    The ``id_token_hint`` lets the provider know which session to terminate;
    without it (cookie lost/expired) most providers reject the request, so we
    only build the URL when we still hold the token.
    """
    cfg = _oidc_cfg(cfg_override)
    if not id_token:
        return None
    try:
        discovery = await _get_oidc_discovery(cfg)
    except httpx.HTTPError:
        return None
    end_session_endpoint = discovery.get("end_session_endpoint")
    if not end_session_endpoint:
        return None
    params = {"id_token_hint": id_token, "client_id": cfg["client_id"]}
    if cfg.get("post_logout_redirect_uri"):
        params["post_logout_redirect_uri"] = cfg["post_logout_redirect_uri"]
    return f"{end_session_endpoint}?{urlencode(params)}"


async def exchange_oidc_code(
    code: str, code_verifier: str, cfg_override: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Exchange the authorization code for the tokens (with the PKCE verifier)."""
    cfg = _oidc_cfg(cfg_override)
    discovery = await _get_oidc_discovery(cfg)
    token_endpoint = discovery["token_endpoint"]
    return await _oidc_json(  # type: ignore[no-any-return]
        "POST",
        token_endpoint,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": cfg["redirect_uri"],
            "code_verifier": code_verifier,
        },
        auth=(cfg["client_id"], cfg["client_secret"]),
    )


async def get_oidc_userinfo(
    access_token: str, cfg_override: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Return the claims of the UserInfo endpoint for an access token."""
    cfg = _oidc_cfg(cfg_override)
    discovery = await _get_oidc_discovery(cfg)
    userinfo_endpoint = discovery["userinfo_endpoint"]
    return await _oidc_json(  # type: ignore[no-any-return]
        "GET", userinfo_endpoint, headers={"Authorization": f"Bearer {access_token}"}
    )
