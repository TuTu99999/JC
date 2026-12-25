"""Hash-chain the audit log and add signed chain anchors."""

import sqlalchemy as sa
from alembic import op

from app.models.foundation import AuditAnchor
from app.services.audit import GENESIS, chain_digest

revision = "0025"
down_revision = "0024"


def upgrade():
    op.add_column("audit_events", sa.Column("prev_hash", sa.String(64)))
    op.add_column("audit_events", sa.Column("chain_hash", sa.String(64)))
    AuditAnchor.__table__.create(op.get_bind(), checkfirst=True)
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, actor, action, entity_type, entity_id, project_id, correlation_id,"
        " created_at, payload FROM audit_events ORDER BY id"
    ))
    previous = GENESIS
    for row in rows.mappings().all():
        current = chain_digest(previous, row)
        bind.execute(
            sa.text("UPDATE audit_events SET prev_hash = :prev, chain_hash = :hash WHERE id = :id"),
            {"prev": previous, "hash": current, "id": row["id"]},
        )
        previous = current


def downgrade():
    raise RuntimeError("Audit chain evidence must not be removed implicitly")
