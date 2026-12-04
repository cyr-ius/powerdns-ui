"""Tests of the Alembic revisions that change data."""

from pathlib import Path

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.database import MIGRATIONS_DIR


def _config(connection: sa.Connection) -> Config:
    """Return an Alembic configuration that runs on this connection."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["connection"] = connection
    return config


def test_0003_drops_the_tokens_of_deleted_users(tmp_path: Path) -> None:
    """Orphan tokens and tokens older than their user are dropped, the others kept."""
    engine = sa.create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    with engine.begin() as connection:
        command.upgrade(_config(connection), "0002")
        connection.execute(
            sa.text(
                "INSERT INTO user (id, username, is_active, is_oidc, is_admin, token_version, "
                "created_at) VALUES (1, 'alice', 1, 0, 0, 0, '2026-01-01 00:00:00'), "
                "(2, 'bob', 1, 0, 1, 0, '2026-06-01 00:00:00')"
            )
        )
        connection.execute(
            sa.text(
                "INSERT INTO personalaccesstoken (id, user_id, name, token_prefix, token_hash, "
                "created_at) VALUES "
                "(10, 1, 'kept', 'pdns_a', 'h10', '2026-02-01 00:00:00'), "
                "(11, 2, 'older than bob', 'pdns_b', 'h11', '2026-03-01 00:00:00'), "
                "(12, 3, 'orphan', 'pdns_c', 'h12', '2026-03-01 00:00:00')"
            )
        )
        command.upgrade(_config(connection), "0003")
        remaining = connection.execute(
            sa.text("SELECT id FROM personalaccesstoken ORDER BY id")
        ).scalars()
        assert list(remaining) == [10]
