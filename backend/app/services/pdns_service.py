"""Client of the PowerDNS Authoritative HTTP API."""

import logging
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from app.config import settings
from app.exceptions import InvalidInputError, PdnsApiError
from app.services.http_limits import request_bytes, request_json

_API_PREFIX = "/api/v1"
# The status probe answers the About page: it must not hang on a dead server.
_STATUS_TIMEOUT = 5.0
# Largest answer read from PowerDNS: room for the zone list of a large server,
# or the export of a zone of a few hundred thousand records.
MAX_RESPONSE_BYTES = 64 * 1024 * 1024

logger = logging.getLogger(__name__)

# One client per process, opened by the application lifespan, so the
# connections to the PowerDNS API are pooled and reused between requests.
_client: httpx.AsyncClient | None = None


async def open_client() -> None:
    """Create the shared PowerDNS API client."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=settings.pdns_auth_api_url,
            headers={"X-API-Key": settings.pdns_auth_api_key.get_secret_value()},
            timeout=30.0,
        )


async def close_client() -> None:
    """Close the shared PowerDNS API client and its connections."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def _get_client() -> httpx.AsyncClient:
    """Return the shared client; it is opened by the lifespan of the app."""
    if _client is None:
        raise RuntimeError("PowerDNS API client is not open")
    return _client


def pdns_error_detail(exc: httpx.HTTPStatusError) -> str:
    """Return the message PowerDNS gave for a failed call, safe to send to the client.

    Never ``str(exc)``: it names the internal URL of the PowerDNS API.
    """
    try:
        body = exc.response.json()
    except ValueError:  # not JSON
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, str) and error:
        return error
    return f"PowerDNS API error (HTTP {exc.response.status_code})"


def pdns_api_error(exc: httpx.HTTPStatusError) -> PdnsApiError:
    """Turn a failed PowerDNS call into an application error for the client."""
    if exc.response.status_code == 404:
        return PdnsApiError(404, "Resource not found")
    return PdnsApiError(exc.response.status_code, pdns_error_detail(exc))


# Would end the path, or be decoded again by PowerDNS, after our checks on the value.
_UNSAFE_IN_PATH = re.compile(r"[?#%\\\x00-\x1f]")


def _api_path(path: str) -> str:
    """Return the full path of a call, or refuse one that a value would redirect.

    The values of a request go into the path: httpx resolves the ".." segments, so
    "zones/x/metadata/.." would reach the zone itself.
    """
    if _UNSAFE_IN_PATH.search(path) or {".", ".."} & set(path.split("/")):
        raise InvalidInputError("Invalid character or name in the request path")
    return f"{_API_PREFIX}{path}"


async def pdns_request(method: str, path: str, **kwargs: Any) -> Any:
    """Call the PowerDNS API and return its JSON response ({} when empty)."""
    return await request_json(_get_client(), method, _api_path(path), MAX_RESPONSE_BYTES, **kwargs)


async def pdns_request_text(method: str, path: str, **kwargs: Any) -> str:
    """Call the PowerDNS API and return its response as text."""
    _, body = await request_bytes(
        _get_client(), method, _api_path(path), MAX_RESPONSE_BYTES, **kwargs
    )
    return body.decode("utf-8", errors="replace")


async def pdns_request_root(path: str) -> Any:
    """Request to pdns without the /v1 prefix (e.g. /api)."""
    return await request_json(_get_client(), "GET", path, MAX_RESPONSE_BYTES)


def public_api_url() -> str:
    """Return the PowerDNS API URL without any credentials it may embed."""
    parts = urlsplit(settings.pdns_auth_api_url)
    netloc = parts.hostname or ""
    if ":" in netloc:
        netloc = f"[{netloc}]"
    if parts.port:
        netloc = f"{netloc}:{parts.port}"
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


async def get_server_status() -> dict[str, Any]:
    """Probe the PowerDNS API and return whether it answers, with its version."""
    try:
        resp = await _get_client().get(f"{_API_PREFIX}/servers/localhost", timeout=_STATUS_TIMEOUT)
        resp.raise_for_status()
        version = resp.json().get("version")
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("PowerDNS API unreachable: %s", type(exc).__name__)
        return {"connected": False, "version": None}
    return {"connected": True, "version": version}
