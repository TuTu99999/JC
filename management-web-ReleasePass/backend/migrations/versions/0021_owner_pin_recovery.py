"""Owner-completed recovery, no old card image is changed."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade():
    op.create_table(
        "recovery_secrets",
        sa.Column("card_id", sa.String(36), sa.ForeignKey("cards.id"), primary_key=True),
        sa.Column("public_key_hex", sa.String(518), nullable=False),
        sa.Column("payload", sa.LargeBinary(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("provisioned", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "pin_recovery_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("card_id", sa.String(36), sa.ForeignKey("cards.id"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("admin_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.BigInteger(), nullable=False),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("operation_id", sa.String(36), sa.ForeignKey("oracle_operations.id")),
    )
    op.create_index("ix_pin_recovery_requests_card_id", "pin_recovery_requests", ["card_id"])
    op.create_index("ix_pin_recovery_requests_owner_id", "pin_recovery_requests", ["owner_id"])
    op.create_index(
        "uq_pin_recovery_open",
        "pin_recovery_requests",
        ["card_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING','APPROVED','ISSUED')"),
    )


def downgrade():
    raise RuntimeError("Recovery custody must not be dropped automatically")
