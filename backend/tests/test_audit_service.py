"""Tests of the audit log retention."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlmodel import delete, select

from app.database import async_session, engine, init_db
from app.models.audit_log import AuditLog
from app.services.audit_service import purge_audit_log


def test_audit_log_retention_by_age_and_by_count() -> None:
    """Old entries go, then only the newest ones are kept; 0 disables a limit."""
    now = datetime.now(UTC)

    async def scenario() -> tuple[int, list[str], int]:
        await init_db()
        try:
            async with async_session() as db:
                await db.exec(delete(AuditLog))  # type: ignore[arg-type]
                for name, age in (("old", 400), ("a", 3), ("b", 2), ("c", 1)):
                    entry = AuditLog(username=name, action="t", resource_type="t")
                    entry.created_at = now - timedelta(days=age)
                    db.add(entry)
                await db.commit()
                untouched = await purge_audit_log(db, 0, 0)
                await purge_audit_log(db, 365, 2)
                kept = (await db.exec(select(AuditLog.username))).all()
                return untouched, sorted(kept), len(kept)
        finally:
            await engine.dispose()

    untouched, kept, count = asyncio.run(scenario())
    assert untouched == 0
    assert kept == ["b", "c"]
    assert count == 2
