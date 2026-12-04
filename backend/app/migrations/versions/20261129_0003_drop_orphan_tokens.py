"""drop the personal access tokens of deleted users

Deleting a user left their personal access tokens behind. SQLite reuses the
id of the last deleted user, so such a token could authenticate as the next
user created. Drop the tokens whose user is gone, and those older than their
user (their first owner was deleted and the id was reused).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_user = sa.table("user", sa.column("id", sa.Integer), sa.column("created_at", sa.DateTime))
_token = sa.table(
    "personalaccesstoken",
    sa.column("id", sa.Integer),
    sa.column("user_id", sa.Integer),
    sa.column("created_at", sa.DateTime),
)


def upgrade() -> None:
    """Delete the orphan tokens and the tokens older than their user."""
    owner_exists = (
        sa.select(_user.c.id)
        .where(_user.c.id == _token.c.user_id, _user.c.created_at <= _token.c.created_at)
        .exists()
    )
    op.execute(sa.delete(_token).where(~owner_exists))


def downgrade() -> None:
    """Nothing to restore: the deleted tokens were not usable by their owner."""
