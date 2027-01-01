"""ACME API keys: creation, zones, verification and the TXT changes they allow."""

import hashlib
import json
import secrets
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_
from sqlalchemy import select as sa_select
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.acme_key import AcmeApiKey
from app.models.user import User


def _hash(raw_key: str) -> str:
    """Return the SHA-256 digest stored for an ACME key."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def _decode_zones(key: AcmeApiKey) -> list[str]:
    """Return the zones of a key: its own zone, or the JSON list of the legacy keys."""
    # ACME keys belonging to a zone have zone_name as their authorized zone
    if key.zone_name:
        return [key.zone_name]
    try:
        result: list[str] = json.loads(key.zones)
        return result
    except ValueError, TypeError:
        return []


async def create_zone_key(
    db: AsyncSession,
    zone_name: str,
    user_id: int,
    name: str,
    comment: str | None = None,
) -> tuple[AcmeApiKey, str]:
    """Create an ACME key of a zone, with a generated secret; return it with that secret."""
    raw = "ak_" + secrets.token_urlsafe(32)
    normalized = zone_name.rstrip(".") + "."
    key = AcmeApiKey(
        user_id=user_id,
        zone_name=normalized,
        name=name,
        key_prefix=raw[:11],
        key_hash=_hash(raw),
        key_type="acme",
        comment=comment,
        zones=json.dumps([normalized]),
    )
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return key, raw


async def list_zone_keys(db: AsyncSession, zone_name: str) -> list[AcmeApiKey]:
    """List the ACME keys of a specific zone."""
    normalized = zone_name.rstrip(".") + "."
    result = await db.exec(
        select(AcmeApiKey).where(
            AcmeApiKey.zone_name == normalized,
            AcmeApiKey.key_type == "acme",
        )
    )
    return list(result.all())


async def get_zone_key(db: AsyncSession, key_id: int, zone_name: str) -> AcmeApiKey | None:
    """Get an ACME key by ID and zone."""
    normalized = zone_name.rstrip(".") + "."
    result = await db.exec(
        select(AcmeApiKey).where(
            AcmeApiKey.id == key_id,
            AcmeApiKey.zone_name == normalized,
            AcmeApiKey.key_type == "acme",
        )
    )
    return result.first()


async def update_zone_key(
    db: AsyncSession,
    key_id: int,
    zone_name: str,
    comment: str | None,
    name: str | None = None,
) -> AcmeApiKey | None:
    """Update the name and/or comment of a zone ACME key."""
    key = await get_zone_key(db, key_id, zone_name)
    if key is None:
        return None
    if name is not None:
        key.name = name
    key.comment = comment
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return key


async def delete_zone_key(db: AsyncSession, key_id: int, zone_name: str) -> bool:
    """Delete an ACME key from a zone."""
    key = await get_zone_key(db, key_id, zone_name)
    if key is None:
        return False
    await db.delete(key)
    await db.commit()
    return True


async def revoke_zone_keys(db: AsyncSession, zone_name: str) -> None:
    """Take a zone away from every ACME key; a key left without a zone is deleted."""
    normalized = zone_name.lower().rstrip(".") + "."
    result = await db.exec(
        select(AcmeApiKey).where(
            or_(
                col(AcmeApiKey.zone_name) == normalized,
                col(AcmeApiKey.zone_name).is_(None),  # legacy keys: a list of zones
            )
        )
    )
    for key in result.all():
        zones = _decode_zones(key)
        kept = [z for z in zones if z.lower().rstrip(".") + "." != normalized]
        if len(kept) == len(zones):
            continue
        if kept:
            key.zones = json.dumps(kept)
            db.add(key)
        else:
            await db.delete(key)
    await db.commit()


async def list_all_keys(db: AsyncSession) -> list[tuple[AcmeApiKey, str, int]]:
    """Return all keys with the creator's username (admin use)."""
    rows = await db.execute(
        sa_select(AcmeApiKey, User.username, User.id)  # type: ignore[call-overload]
        .join(User, AcmeApiKey.user_id == User.id, isouter=True)
        .order_by(AcmeApiKey.created_at)
    )
    return [(key, username, uid) for key, username, uid in rows.all()]


async def reassign_key_owner(db: AsyncSession, key_id: int, user_id: int) -> AcmeApiKey | None:
    """Reassign the owner of a key to another user (admin use)."""
    result = await db.exec(select(AcmeApiKey).where(AcmeApiKey.id == key_id))
    key = result.first()
    if key is None:
        return None
    key.user_id = user_id
    db.add(key)
    await db.commit()
    await db.refresh(key)
    return key


async def delete_key_any(db: AsyncSession, key_id: int) -> bool:
    """Delete any key by ID (admin use)."""
    result = await db.exec(select(AcmeApiKey).where(AcmeApiKey.id == key_id))
    key = result.first()
    if key is None:
        return False
    await db.delete(key)
    await db.commit()
    return True


async def verify_key(db: AsyncSession, raw_key: str) -> AcmeApiKey | None:
    """Look up a key by its SHA-256 hash and record its last use."""
    result = await db.exec(select(AcmeApiKey).where(AcmeApiKey.key_hash == _hash(raw_key)))
    key = result.first()
    if key is not None:
        key.last_used_at = datetime.now(UTC)
        db.add(key)
        await db.commit()
        await db.refresh(key)
    return key


def key_to_response(key: AcmeApiKey) -> dict[str, Any]:
    """Return a key as an API response, without its secret."""
    return {
        "id": key.id,
        "name": key.name,
        "key_prefix": key.key_prefix,
        "zones": _decode_zones(key),
        "zone_name": key.zone_name,
        "comment": key.comment,
        "created_at": key.created_at,
        "last_used_at": key.last_used_at,
    }
