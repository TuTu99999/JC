"""Pull GitHub Actions builds into the APK store with their provenance."""

from alembic import op

from app.models.ci import CiBuild, CiIdentity, CiSource

revision = "0026"
down_revision = "0025"


def upgrade():
    for table in (CiSource.__table__, CiIdentity.__table__, CiBuild.__table__):
        table.create(op.get_bind(), checkfirst=True)


def downgrade():
    for table in (CiBuild.__table__, CiIdentity.__table__, CiSource.__table__):
        table.drop(op.get_bind(), checkfirst=True)
