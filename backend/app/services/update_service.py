"""Check GitHub for a newer release of the application.

An outgoing call: it goes through the proxy of the environment (``HTTPS_PROXY``,
``NO_PROXY``), has a timeout and a bounded response size, and is disabled by
``UPDATE_CHECK_ENABLED=false``. The answer is cached in memory: every worker asks
GitHub at most once per hour.
"""

import logging
import time
from dataclasses import dataclass

import httpx

from app.config import GITHUB_REPOSITORY
from app.services.http_limits import ResponseTooLargeError, request_json

logger = logging.getLogger(__name__)

RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
RELEASE_PAGE_PREFIX = f"https://github.com/{GITHUB_REPOSITORY}/releases/"
CACHE_TTL_S = 3600.0
TIMEOUT_S = 5.0
MAX_RESPONSE_BYTES = 256 * 1024


@dataclass(frozen=True)
class Release:
    """The latest release published on GitHub."""

    version: str
    url: str


_cache: tuple[float, Release | None] | None = None


def clear_cache() -> None:
    """Forget the cached answer (tests)."""
    global _cache
    _cache = None


async def _fetch_release() -> Release | None:
    """Ask GitHub for the latest release; None when it cannot be read."""
    async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=False) as client:
        data = await request_json(
            client,
            "GET",
            RELEASE_URL,
            MAX_RESPONSE_BYTES,
            headers={"Accept": "application/vnd.github+json"},
        )
    if not isinstance(data, dict):
        return None
    tag, url = data.get("tag_name"), data.get("html_url")
    # The URL becomes a link in the interface: only a release page of the project.
    if not isinstance(tag, str) or not isinstance(url, str):
        return None
    if not url.startswith(RELEASE_PAGE_PREFIX):
        return None
    return Release(version=tag.removeprefix("v"), url=url)


async def latest_release() -> Release | None:
    """Return the latest release, from the cache when it is recent enough."""
    global _cache
    now = time.monotonic()
    if _cache is not None and now - _cache[0] < CACHE_TTL_S:
        return _cache[1]
    try:
        release = await _fetch_release()
    except (httpx.HTTPError, ValueError, ResponseTooLargeError) as exc:
        logger.warning("Update check failed: %s", type(exc).__name__)
        release = None
    _cache = (now, release)
    return release
