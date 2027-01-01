"""connector secrets as text

Widens ``oidcsettings.client_secret`` and ``smtpsettings.password``: they are now
encrypted, and an encrypted value does not always fit in 255 characters. The
application encrypts the existing values at startup.

Revision ID: 0006
Revises: 0005
Create Date: 2027-01-01 14:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = (("oidcsettings", "client_secret"), ("smtpsettings", "password"))


def upgrade() -> None:
    """Turn both columns into TEXT."""
    for table, column in _COLUMNS:
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sqlmodel.sql.sqltypes.AutoString(),
                type_=sa.Text(),
                existing_nullable=False,
            )


def downgrade() -> None:
    """Empty the encrypted secrets, which the older version cannot read, and narrow back."""
    for table, column in _COLUMNS:
        target = sa.table(table, sa.column(column, sa.Text()))
        op.execute(
            target.update()
            .where(target.c[column].like(op.inline_literal("enc:v1:%")))
            .values({column: op.inline_literal("")})
        )
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column(
                column,
                existing_type=sa.Text(),
                type_=sqlmodel.sql.sqltypes.AutoString(),
                existing_nullable=False,
            )
