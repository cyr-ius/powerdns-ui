"""Trusted-proxy aware client IP resolution.

The ``X-Forwarded-*`` headers are attacker-controlled: any client can set them. We therefore
only honour them when the *direct* peer (the TCP source) is a configured trusted
proxy, walking ``X-Forwarded-For`` right-to-left and skipping trusted hops to recover the
real client address. Without ``trusted_proxies`` configured they are
ignored entirely and the direct peer is used, which prevents IP spoofing.
"""

import ipaddress
from functools import lru_cache

from fastapi import Request

from app.config import settings

_Networks = tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]


@lru_cache(maxsize=8)
def _parse_networks(raw: str) -> _Networks:
    """Parse the comma-separated TRUSTED_PROXIES networks (cached)."""
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            networks.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            continue  # ignore malformed entries rather than crash at startup
    return tuple(networks)


def _in_trusted(ip: str, networks: _Networks) -> bool:
    """Tell whether an address belongs to one of the trusted networks."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in networks)


def from_trusted_proxy(request: Request) -> bool:
    """Tell whether the direct peer is a proxy of TRUSTED_PROXIES."""
    peer = request.client.host if request.client else None
    return peer is not None and _in_trusted(peer, _parse_networks(settings.trusted_proxies))


def get_client_ip(request: Request) -> str | None:
    """Return the real client IP, honouring X-Forwarded-For only via trusted proxies."""
    peer = request.client.host if request.client else None
    if not from_trusted_proxy(request):
        return peer
    networks = _parse_networks(settings.trusted_proxies)

    forwarded_for = request.headers.get("x-forwarded-for")
    if not forwarded_for:
        return peer
    parts = [p.strip() for p in forwarded_for.split(",") if p.strip()]
    # Right-to-left: the first hop that is not itself a trusted proxy is the client.
    for candidate in reversed(parts):
        if not _in_trusted(candidate, networks):
            return candidate
    return parts[0] if parts else peer
