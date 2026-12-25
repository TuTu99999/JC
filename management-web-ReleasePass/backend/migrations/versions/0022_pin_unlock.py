"""Separate PIN recovery from authenticated retry unlock; preserve every old card."""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade():
    op.add_column(
        "pin_recovery_requests",
        sa.Column("purpose", sa.String(16), nullable=False, server_default="PIN_RESET"),
    )
    op.create_check_constraint(
        "ck_pin_recovery_purpose", "pin_recovery_requests", "purpose IN ('PIN_RESET','PIN_UNLOCK')"
    )
    # 0016 creates these tables from model metadata on a fresh database.
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("oracle_cards")}
    if "pin_unlock_supported" not in existing:
        op.add_column(
            "oracle_cards",
            sa.Column(
                "pin_unlock_supported", sa.Boolean(), nullable=False, server_default=sa.false()
            ),
        )
    if "pin_unlock_counter" not in existing:
        op.add_column(
            "oracle_cards",
            sa.Column("pin_unlock_counter", sa.BigInteger(), nullable=False, server_default="0"),
        )


def downgrade():
    raise RuntimeError("PIN recovery history must not be dropped automatically")
