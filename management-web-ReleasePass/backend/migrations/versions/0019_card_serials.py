"""Allocate serial Card IDs without changing existing card identities."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    op.create_table(
        "card_serial_counters",
        sa.Column("year", sa.Integer(), primary_key=True),
        sa.Column("last_number", sa.Integer(), nullable=False),
        sa.CheckConstraint("last_number BETWEEN 1 AND 259974"),
    )


def downgrade() -> None:
    # Removing this counter would allow reissuing an existing serial on upgrade.
    raise RuntimeError("Card serial allocation cannot be downgraded safely.")
