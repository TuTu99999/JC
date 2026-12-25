"""Separate Developer card confirmation before submitting a release."""

from alembic import op

from app.models.submissions import DeveloperSubmission

revision = "0024"
down_revision = "0023"


def upgrade():
    DeveloperSubmission.__table__.create(op.get_bind(), checkfirst=True)


def downgrade():
    raise RuntimeError("Developer signature evidence must not be removed implicitly")
