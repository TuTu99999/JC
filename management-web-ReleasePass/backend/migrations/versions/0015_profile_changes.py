"""Store pending profile changes requiring cardholder consent.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.create_table(
        "profile_changes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("card_id", sa.String(36), sa.ForeignKey("cards.id"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("profile_version", sa.Integer(), nullable=False),
        sa.Column("fields", postgresql.JSONB(none_as_null=True)),
        sa.Column("photo", sa.LargeBinary()),
        sa.Column("photo_sha256", sa.String(64)),
        sa.Column("photo_content_type", sa.String(20)),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("nonce", sa.String(64), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "COMPLETED", "EXPIRED", "CANCELLED", name="profile_change_status"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.BigInteger(), nullable=False),
        sa.Column("completed_at", sa.BigInteger()),
        sa.Column("completed_session_id", sa.String(36), sa.ForeignKey("sessions.id")),
    )
    op.create_index("ix_profile_changes_card_id", "profile_changes", ["card_id"])


def downgrade() -> None:
    op.drop_table("profile_changes")
    sa.Enum(name="profile_change_status").drop(op.get_bind())
