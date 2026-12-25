"""Add native Oracle support and protect non-searchable personal fields."""

from base64 import b64encode

import sqlalchemy as sa
from alembic import op

from app.config import Settings
from app.security.crypto import encrypt

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    connection = op.get_bind()
    # Table metadata is versioned by this migration; existing legacy native
    # tables are validated by migrate_legacy_native.py before the lineage moves.
    from app.models.oracle import (
        OracleCard,
        OracleDecision,
        OracleOperation,
        OracleReceipt,
        OracleSession,
    )

    for model in (OracleCard, OracleOperation, OracleSession, OracleDecision, OracleReceipt):
        model.__table__.create(connection, checkfirst=True)
    columns = {x["name"] for x in sa.inspect(connection).get_columns("artifacts")}
    if "archived_by" not in columns:
        op.add_column(
            "artifacts",
            sa.Column(
                "archived_by",
                sa.String(36),
                sa.ForeignKey("users.id", name="fk_artifacts_archived_by"),
            ),
        )
    if "archive_reason" not in columns:
        op.add_column("artifacts", sa.Column("archive_reason", sa.Text()))
    fields = {
        "profiles": ("display_name", "email", "department", "job_title"),
        "cards": ("revoked_reason",),
        "release_requests": ("reason",),
        "request_events": ("reason",),
        "deployments": ("reason",),
        "quota_grants": ("reason", "cancellation_reason"),
        "artifacts": ("archive_reason",),
        "profile_changes": ("fields",),
    }
    key = getattr(connection.dialect, "releasepass_field_key", None) or Settings().audit_key_bytes
    for table, names in fields.items():
        pk = "user_id" if table == "profiles" else "id"
        for column in names:
            op.alter_column(table, column, type_=sa.Text(), postgresql_using=f"{column}::text")
            for identity, value in connection.execute(
                sa.text(f"SELECT {pk},{column} FROM {table}")
            ):
                if value is None or value.startswith("rpf1:"):
                    continue
                sealed = (
                    "rpf1:"
                    + b64encode(encrypt(key, value.encode(), f"{table}.{column}".encode())).decode()
                )
                connection.execute(
                    sa.text(f"UPDATE {table} SET {column}=:value WHERE {pk}=:id"),
                    {"value": sealed, "id": identity},
                )


def downgrade() -> None:
    raise RuntimeError("Restore a verified backup; never silently decrypt cardholder fields.")
