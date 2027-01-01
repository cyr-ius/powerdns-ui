"""Record types: the global catalogue and the types allowed on each zone."""

from typing import Any

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.record_type import RecordType
from app.models.zone_record_type import ZoneRecordType


async def list_record_types(db: AsyncSession) -> list[RecordType]:
    """Return every record type of the catalogue, by name."""
    result = await db.exec(select(RecordType).order_by(RecordType.name))
    return list(result.all())


async def get_record_type(db: AsyncSession, rt_id: int) -> RecordType | None:
    """Return the record type with this id, if any."""
    result = await db.exec(select(RecordType).where(RecordType.id == rt_id))
    return result.first()


async def get_record_type_by_name(db: AsyncSession, name: str) -> RecordType | None:
    """Return the record type with this name, if any."""
    result = await db.exec(select(RecordType).where(RecordType.name == name))
    return result.first()


async def create_record_type(
    db: AsyncSession, name: str, enabled: bool, applicable_to: str
) -> RecordType:
    """Add a record type to the catalogue."""
    rt = RecordType(name=name, enabled=enabled, applicable_to=applicable_to)
    db.add(rt)
    await db.commit()
    await db.refresh(rt)
    return rt


async def update_record_type(db: AsyncSession, rt: RecordType, data: dict[str, Any]) -> RecordType:
    """Apply the given fields to a record type."""
    for key, value in data.items():
        setattr(rt, key, value)
    db.add(rt)
    await db.commit()
    await db.refresh(rt)
    return rt


async def delete_record_type(db: AsyncSession, rt: RecordType) -> None:
    """Remove a record type from the catalogue."""
    await db.delete(rt)
    await db.commit()


async def _enabled_global_types(db: AsyncSession) -> list[str]:
    """Return the names of the enabled record types of the catalogue."""
    result = await db.exec(
        select(RecordType).where(RecordType.enabled == True).order_by(RecordType.name)  # noqa: E712
    )
    return [rt.name for rt in result.all()]


async def get_zone_record_types(db: AsyncSession, zone_id: str) -> tuple[list[str], bool]:
    """Return the types allowed on a zone, and whether the zone has its own list.

    A zone without its own list allows the enabled types of the catalogue.
    """
    result = await db.exec(select(ZoneRecordType).where(ZoneRecordType.zone_id == zone_id))
    rows = result.all()
    if rows:
        return sorted(r.record_type_name for r in rows), True
    return await _enabled_global_types(db), False


def is_reserved_type(name: str) -> bool:
    """Tell whether only a super admin may write this type: LUA, whose code runs in PowerDNS.

    The generic ``TYPEnnn`` names are reserved too: PowerDNS reads several of
    them as LUA (TYPE65402, TYPE130938, TYPE65402x...).
    """
    name = name.upper()
    return name == "LUA" or name.startswith("TYPE")


async def refused_record_types(db: AsyncSession, zone_id: str, types: set[str]) -> list[str]:
    """Return those of ``types`` that a user who is not a super admin may not write in a zone.

    The reserved types are refused even when the list of the zone has them.

    ``zone_id`` is the id given by PowerDNS, never the one of the request: it
    accepts several spellings of a zone, and the list is stored under one.
    """
    allowed, _ = await get_zone_record_types(db, zone_id)
    writable = {name for name in allowed if not is_reserved_type(name)}
    return sorted({name.upper() for name in types} - writable)


async def set_zone_record_types(
    db: AsyncSession, zone_id: str, types: list[str]
) -> tuple[list[str], bool]:
    """Replace the list of a zone; an empty list falls back to the catalogue."""
    existing = await db.exec(select(ZoneRecordType).where(ZoneRecordType.zone_id == zone_id))
    for row in existing.all():
        await db.delete(row)
    for type_name in types:
        db.add(ZoneRecordType(zone_id=zone_id, record_type_name=type_name.upper()))
    await db.commit()
    if not types:
        return await _enabled_global_types(db), False
    return sorted(t.upper() for t in types), True
