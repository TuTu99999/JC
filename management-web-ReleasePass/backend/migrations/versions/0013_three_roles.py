"""Merge project roles.

Revision ID: 0013
Revises: 0012

Downgrade restores the old enum only. It cannot restore removed AUDITOR
memberships or distinguish converted OPERATOR memberships from existing APPROVERs.
"""

from alembic import op
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.services.audit import record_audit

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.execute("LOCK TABLE memberships IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """
        INSERT INTO memberships (project_id, user_id, role)
        SELECT project_id, user_id, 'APPROVER'::project_role
        FROM memberships WHERE role = 'OPERATOR'
        ON CONFLICT (project_id, user_id, role) DO NOTHING
        """
    )
    bind = op.get_bind()
    removed = bind.execute(
        text("DELETE FROM memberships WHERE role = 'AUDITOR' RETURNING project_id, user_id")
    ).all()
    if removed:
        key = Settings().audit_key_bytes
        with Session(bind) as session:
            for project_id, user_id in removed:
                record_audit(
                    session,
                    key,
                    actor="system:migration",
                    action="membership.legacy_role_removed",
                    entity_type="membership",
                    entity_id=user_id,
                    project_id=project_id,
                    correlation_id="0013_three_roles",
                    payload={"role": "AUDITOR"},
                    chain=False,
                )
            session.flush()
    op.execute("DELETE FROM memberships WHERE role = 'OPERATOR'")
    op.execute("ALTER TYPE project_role RENAME TO project_role_old")
    op.execute("CREATE TYPE project_role AS ENUM ('DEVELOPER', 'APPROVER')")
    _cast_and_drop_old_role()


def downgrade() -> None:
    op.execute("ALTER TYPE project_role RENAME TO project_role_old")
    op.execute(
        "CREATE TYPE project_role AS ENUM ('DEVELOPER', 'APPROVER', 'OPERATOR', 'AUDITOR')"
    )
    _cast_and_drop_old_role()


def _cast_and_drop_old_role() -> None:
    op.execute(
        "ALTER TABLE memberships ALTER COLUMN role TYPE project_role USING role::text::project_role"
    )
    op.execute("DROP TYPE project_role_old")
