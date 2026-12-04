"""theme of the user

Adds ``user.theme``: the interface theme (auto, light or dark) is kept per user
on the server, not only in the browser.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03 20:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the theme column."""
    with op.batch_alter_table("user") as batch_op:
        batch_op.add_column(
            sa.Column(
                "theme",
                sqlmodel.sql.sqltypes.AutoString(length=10),
                nullable=False,
                server_default="auto",
            )
        )


def downgrade() -> None:
    """Drop the theme column."""
    with op.batch_alter_table("user") as batch_op:
        batch_op.drop_column("theme")
