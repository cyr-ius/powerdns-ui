"""Database engine, session, migrations and default data."""

from collections.abc import AsyncGenerator
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Text, type_coerce, update
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import settings

# DATABASE_ECHO logs the statements, never their values: some rows hold secrets
# (SMTP and OIDC connectors), and the hashes of passwords and tokens.
engine = create_async_engine(
    settings.database_url, echo=settings.database_echo, hide_parameters=True
)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# Import all models so SQLModel.metadata is complete (Alembic autogenerate)
from app.encryption import ENCRYPTED_PREFIX  # noqa: E402
from app.models import (  # noqa: F401, E402
    account,
    acme_key,
    audit_log,
    oidc_settings,
    rate_limit,
    record_type,
    smtp_settings,
    syslog_settings,
    token,
    user,
    zone_record_type,
)
from app.models.oidc_settings import OidcSettings  # noqa: E402
from app.models.record_type import RecordType  # noqa: E402
from app.models.smtp_settings import SmtpSettings  # noqa: E402

DEFAULT_RECORD_TYPES = [
    ("A", True, "direct"),
    ("AAAA", True, "direct"),
    ("CAA", True, "direct"),
    ("CNAME", True, "direct"),
    ("DNAME", True, "both"),
    ("LOC", True, "both"),
    ("MX", True, "direct"),
    ("NS", True, "both"),
    ("PTR", True, "both"),
    ("SOA", True, "both"),
    ("SPF", True, "direct"),
    ("SRV", True, "direct"),
    ("TXT", True, "both"),
]


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _run_migrations(connection: Connection) -> None:
    """Bring the schema to the latest Alembic revision on the given connection."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def _encrypt_clear_secrets(session: AsyncSession) -> None:
    """Encrypt the connector secrets that an older version stored in clear."""
    if not settings.secret_key_is_durable:
        return
    for model, name in ((OidcSettings, "client_secret"), (SmtpSettings, "password")):
        column = model.__table__.c[name]  # type: ignore[union-attr]
        stored = type_coerce(column, Text)  # as it is in the database
        for value in (await session.exec(select(stored))).all():
            if value and not value.startswith(ENCRYPTED_PREFIX):
                await session.exec(update(model).where(stored == value).values({name: value}))
    await session.commit()


async def init_db() -> None:
    """Migrate the schema, encrypt the old secrets and seed the default record types."""
    async with engine.begin() as conn:
        await conn.run_sync(_run_migrations)
    async with async_session() as session:
        await _encrypt_clear_secrets(session)
        if (await session.exec(select(RecordType))).first() is None:
            session.add_all(
                RecordType(name=name, enabled=enabled, applicable_to=applicable_to)
                for name, enabled, applicable_to in DEFAULT_RECORD_TYPES
            )
            await session.commit()


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Yield a session for one request; it is rolled back on error."""
    async with async_session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
