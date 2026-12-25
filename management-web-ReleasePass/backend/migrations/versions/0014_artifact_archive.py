"""Add artifact archive metadata.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.add_column("artifacts", sa.Column("archived_at", sa.BigInteger()))
    op.add_column("artifacts", sa.Column("archived_by", sa.String(36)))
    op.create_foreign_key("fk_artifacts_archived_by", "artifacts", "users", ["archived_by"], ["id"])
    op.add_column("artifacts", sa.Column("archive_reason", sa.Text()))
    op.add_column(
        "artifacts", sa.Column("version", sa.Integer(), nullable=False, server_default="1")
    )


def downgrade() -> None:
    op.drop_column("artifacts", "version")
    op.drop_column("artifacts", "archive_reason")
    op.drop_constraint("fk_artifacts_archived_by", "artifacts", type_="foreignkey")
    op.drop_column("artifacts", "archived_by")
    op.drop_column("artifacts", "archived_at")
