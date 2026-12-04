"""Tests of the audit log: retention and sorted listing."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlmodel import delete, select

from app.database import async_session, engine, init_db
from app.models.audit_log import AuditLog
from app.services.audit_service import list_audit_logs, purge_audit_log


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


def test_audit_log_list_sorts_by_a_column_in_both_directions() -> None:
    """The newest entries come first by default; another column sorts the whole log."""
    now = datetime.now(UTC)

    async def scenario() -> tuple[list[str], list[str], list[str]]:
        await init_db()
        try:
            async with async_session() as db:
                for name, age in (("bob", 1), ("alice", 3), ("carol", 2)):
                    entry = AuditLog(username=name, action="sort-test", resource_type="t")
                    entry.created_at = now - timedelta(days=age)
                    db.add(entry)
                await db.commit()

                async def names(**sort: str) -> list[str]:
                    logs = await list_audit_logs(db, action="sort-test", **sort)  # type: ignore[arg-type]
                    return [log.username for log in logs]

                return (
                    await names(),
                    await names(sort="username", order="asc"),
                    await names(sort="username"),
                )
        finally:
            await engine.dispose()

    newest_first, by_name, by_name_desc = asyncio.run(scenario())
    assert newest_first == ["bob", "carol", "alice"]
    assert by_name == ["alice", "bob", "carol"]
    assert by_name_desc == ["carol", "bob", "alice"]
