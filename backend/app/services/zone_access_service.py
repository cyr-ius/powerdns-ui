"""Zone ids and the rules on who may own a zone name, shared by the zone and catalog code."""

import re
from typing import Any

from sqlmodel.ext.asyncio.session import AsyncSession

from app.exceptions import InvalidInputError, PermissionDeniedError
from app.services import acme_service, record_type_service
from app.services.audit_service import AuditLogger
from app.services.pdns_service import pdns_request

SERVER = "/servers/localhost"

# Roles of a user on an account, from the weakest to the strongest.
ROLE_LEVELS: dict[str, int] = {"viewer": 0, "manager": 1, "admin": 2}

# PowerDNS zone ids keep [A-Za-z0-9.-] and escape any other character as =XX
# (e.g. "/" as "=2F"). "." and ".." would be read as dot segments of the API URL.
_ZONE_ID_RE = re.compile(r"[A-Za-z0-9._=-]{1,255}")


def check_zone_id(zone_id: str) -> None:
    """Reject a zone id that is not a PowerDNS zone id, before it goes into an API path."""
    if zone_id in (".", "..") or not _ZONE_ID_RE.fullmatch(zone_id):
        raise InvalidInputError("Invalid zone id")


async def forget_zone(db: AsyncSession, zone: dict[str, Any]) -> None:
    """Drop what the application keeps about a zone: its ACME keys and record types.

    Called when a zone is deleted, and when one is created, since the former zone
    of that name may have been deleted outside the application. Otherwise the keys
    of the former owner would stay valid on the zone of the new one.
    """
    await acme_service.revoke_zone_keys(db, zone["name"])
    await record_type_service.set_zone_record_types(db, zone["id"], [])


async def ensure_no_foreign_parent_zone(
    name: str, account: str, audit: AuditLogger, resource: str
) -> None:
    """Refuse a zone nested under a zone of another account.

    PowerDNS answers from the most specific zone: a ``www.example.org.`` zone
    would take over that name from the owner of ``example.org.``. Only a super
    administrator may create one; the caller skips this check for them.
    """
    fqdn = name.lower().rstrip(".") + "."
    zones: list[dict[str, Any]] = await pdns_request("GET", f"{SERVER}/zones")
    for zone in zones:
        parent = (zone.get("name") or "").lower().rstrip(".") + "."
        if parent != "." and fqdn.endswith("." + parent) and (zone.get("account") or "") != account:
            detail = "A parent zone of this name belongs to another account"
            await audit.failure("create", resource, name, {"detail": detail})
            raise PermissionDeniedError(detail)
