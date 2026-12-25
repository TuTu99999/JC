"""Validate and upgrade the legacy native 0017 lineage without resetting data.

Run against a restored clone first. This performs the actual missing migrations
in one PostgreSQL transaction, then records the new lineage. It never uses stamp
to skip schema work. Existing rows, ciphertext and card counters must be identical.
"""

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))


def upgrade(connection, key):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from app.security.fields import EncryptedText
    from sqlalchemy import inspect, text

    def snapshot():
        result = {}
        for table in inspect(connection).get_table_names():
            if table == "alembic_version":
                continue
            columns = [c["name"] for c in inspect(connection).get_columns(table)]
            quoted = ",".join('"' + c + '"' for c in columns)
            rows = connection.execute(
                text(
                    f'SELECT row_to_json(t)::text FROM (SELECT {quoted} FROM "{table}") t'
                )
            ).scalars()
            digest = hashlib.sha256()
            values = sorted(rows)
            for row in values:
                digest.update(row.encode() + b"\n")
            result[table] = {
                "columns": columns,
                "count": len(values),
                "sha256": digest.hexdigest(),
            }
        return result

    revision = connection.execute(
        text("SELECT version_num FROM alembic_version")
    ).scalar_one()
    if revision != "0017":
        raise RuntimeError("Only the archived legacy native revision 0017 is supported")
    tables = set(inspect(connection).get_table_names())
    if (
        not {"oracle_cards", "oracle_operations", "oracle_receipts", "original_records"}
        <= tables
    ):
        raise RuntimeError("Not a legacy native schema")
    if "profile_changes" in tables:
        raise RuntimeError("Unexpected partially migrated schema")
    roles = set(
        connection.execute(
            text("SELECT unnest(enum_range(NULL::project_role))::text")
        ).scalars()
    )
    if roles != {"DEVELOPER", "APPROVER"}:
        raise RuntimeError("Migrate legacy roles before converting the schema lineage")
    before = snapshot()
    for table, columns in {
        "profiles": ("display_name", "email", "department", "job_title"),
        "cards": ("revoked_reason",),
        "release_requests": ("reason",),
        "request_events": ("reason",),
        "deployments": ("reason",),
        "quota_grants": ("reason", "cancellation_reason"),
    }.items():
        for column in columns:
            for value in connection.execute(
                text(f'SELECT "{column}" FROM "{table}"')
            ).scalars():
                if value is not None:
                    EncryptedText(f"{table}.{column}").process_result_value(
                        value, connection.dialect
                    )
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        for filename in ("0015_profile_changes.py", "0016_native_oracle.py"):
            spec = importlib.util.spec_from_file_location(
                "native_upgrade", REPO / "backend/migrations/versions" / filename
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.upgrade()
    # Compare exactly the pre-existing columns, excluding the new nullable ones.
    for table, original in before.items():
        columns = ",".join('"' + c + '"' for c in original["columns"])
        rows = sorted(
            connection.execute(
                text(
                    f'SELECT row_to_json(t)::text FROM (SELECT {columns} FROM "{table}") t'
                )
            ).scalars()
        )
        digest = hashlib.sha256()
        for row in rows:
            digest.update(row.encode() + b"\n")
        if len(rows) != original["count"] or digest.hexdigest() != original["sha256"]:
            raise RuntimeError(
                f"Existing data changed in {table}; transaction rolled back"
            )
    connection.execute(text("UPDATE alembic_version SET version_num='0016'"))
    return {
        "from": "legacy-native-0017",
        "to": "main-native-0016",
        "tables_verified": len(before),
        "counts": {name: row["count"] for name, row in before.items()},
        "existing_rows_unchanged": True,
    }


def main():
    from app.config import Settings
    from app.db import make_engine
    from sqlalchemy import text
    from sqlalchemy.engine import make_url

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--database", required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    settings = Settings(_env_file=args.env_file)
    url = make_url(settings.database_url).set(database=args.database)
    settings.database_url = url.render_as_string(hide_password=False)
    engine = make_engine(settings)
    if not args.apply:
        with engine.connect() as conn:
            print(
                json.dumps(
                    {
                        "database": args.database,
                        "revision": conn.scalar(
                            text("SELECT version_num FROM alembic_version")
                        ),
                        "changed": False,
                    }
                )
            )
        return
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout='10s'"))
        conn.execute(text("SELECT pg_advisory_xact_lock(72189301)"))
        result = upgrade(conn, settings.audit_key_bytes)
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
