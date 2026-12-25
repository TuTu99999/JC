"""Archive obsolete demo deployments without breaking signed baselines."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    op.add_column("deployments", sa.Column("archived_at", sa.BigInteger(), nullable=True))
    op.create_index("ix_deployments_archived_at", "deployments", ["archived_at"])


def downgrade() -> None:
    op.drop_index("ix_deployments_archived_at", table_name="deployments")
    op.drop_column("deployments", "archived_at")
