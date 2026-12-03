"""forced password change, token last use and shared rate limiting

Adds ``user.must_change_password`` (the initial admin and a CLI reset must pick
their own password), ``personalaccesstoken.last_used_at`` and the
``ratelimitcounter`` table, which shares the rate limiting budgets between the
Uvicorn workers.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns and the rate limiting table."""
    with op.batch_alter_table("user") as batch_op:
        batch_op.add_column(
            sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default="0")
        )
    with op.batch_alter_table("personalaccesstoken") as batch_op:
        batch_op.add_column(sa.Column("last_used_at", sa.DateTime(), nullable=True))
    op.create_table(
        "ratelimitcounter",
        sa.Column("key", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column("window_start", sa.Integer(), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_ratelimitcounter_window_start", "ratelimitcounter", ["window_start"])


def downgrade() -> None:
    """Drop the rate limiting table and the columns."""
    op.drop_index("ix_ratelimitcounter_window_start", table_name="ratelimitcounter")
    op.drop_table("ratelimitcounter")
    with op.batch_alter_table("personalaccesstoken") as batch_op:
        batch_op.drop_column("last_used_at")
    with op.batch_alter_table("user") as batch_op:
        batch_op.drop_column("must_change_password")
