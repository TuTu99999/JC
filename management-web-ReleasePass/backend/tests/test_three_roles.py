import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, load_only

from app.cli import seed_dev
from app.config import BACKEND_DIR, Settings
from app.models.accounts import Membership, Project, User
from app.models.foundation import AuditEvent
from app.services.accounts import passwords
from app.services.audit import read_audit_payload


@pytest.mark.parametrize("database", ["0012"], indirect=True)
def test_migrate_legacy_memberships(
    database: tuple[Settings, Engine], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, engine = database
    monkeypatch.setenv("AUDIT_KEY", settings.audit_key_bytes.hex())
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO projects (id, name) VALUES ('p1', 'P1'), ('p2', 'P2')"))
        conn.execute(
            text(
                """
                INSERT INTO users (id, username, password_hash, active, is_admin)
                VALUES ('u1', 'first', 'unused', true, false),
                       ('u2', 'second', 'unused', true, false)
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO memberships (project_id, user_id, role)
                VALUES ('p1', 'u1', 'OPERATOR'), ('p1', 'u1', 'APPROVER'),
                       ('p1', 'u1', 'DEVELOPER'), ('p1', 'u2', 'AUDITOR'),
                       ('p2', 'u1', 'AUDITOR'), ('p2', 'u2', 'OPERATOR')
                """
            )
        )
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        # This test covers the reversible role migration, before the native
        # encryption migration which deliberately requires backup restoration.
        command.upgrade(config, "0015")

    expected = {
        ("p1", "u1", "APPROVER"),
        ("p1", "u1", "DEVELOPER"),
        ("p2", "u2", "APPROVER"),
    }
    membership_sql = text("SELECT project_id, user_id, role::text FROM memberships")
    enum_sql = text("SELECT unnest(enum_range(NULL::project_role))::text")
    with Session(engine) as session:
        assert set(session.execute(membership_sql)) == expected
        assert session.scalars(enum_sql).all() == ["DEVELOPER", "APPROVER"]
        # At 0015 the hash-chain columns (0025) do not exist yet: load only the older ones.
        skip = ("id", "prev_hash", "chain_hash")
        legacy = [getattr(AuditEvent, c.name) for c in AuditEvent.__table__.c if c.name not in skip]
        events = session.scalars(select(AuditEvent).options(load_only(*legacy))).all()
        assert len(events) == 2
        assert {(event.project_id, event.entity_id) for event in events} == {
            ("p1", "u2"),
            ("p2", "u1"),
        }
        for event in events:
            assert event.action == "membership.legacy_role_removed"
            assert event.entity_type == "membership"
            assert read_audit_payload(event, settings.audit_key_bytes) == {"role": "AUDITOR"}

    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0012")
        assert conn.scalars(enum_sql).all() == ["DEVELOPER", "APPROVER", "OPERATOR", "AUDITOR"]
        assert set(conn.execute(membership_sql)) == expected


def test_seed_dev_accounts(database: tuple[Settings, Engine]) -> None:
    settings, engine = database
    password = "test-seed-password"
    settings = settings.model_copy(
        update={"app_env": "dev", "dev_seed_password": SecretStr(password)}
    )
    for _ in range(2):
        with Session(engine) as session, session.begin():
            seed_dev(session, settings)

    with Session(engine) as session:
        users = session.scalars(select(User)).all()
        assert {user.username: user.is_admin for user in users} == {
            "admin": True,
            "dev1": False,
            "appr1": False,
            "appr2": False,
            "dev_appr": False,
            "multi1": False,
            "admin_appr": True,
        }
        assert all(passwords.verify(user.password_hash, password) for user in users)
        memberships = session.execute(
            select(User.username, Project.name, Membership.role)
            .select_from(Membership)
            .join(User)
            .join(Project, Project.id == Membership.project_id)
        )
        assert {(username, project, role.value) for username, project, role in memberships} == {
            ("dev1", "P1-Demo", "DEVELOPER"),
            ("appr1", "P1-Demo", "APPROVER"),
            ("appr2", "P1-Demo", "APPROVER"),
            ("dev_appr", "P1-Demo", "DEVELOPER"),
            ("dev_appr", "P1-Demo", "APPROVER"),
            ("multi1", "P1-Demo", "DEVELOPER"),
            ("multi1", "P2-Other", "APPROVER"),
            ("admin_appr", "P1-Demo", "APPROVER"),
        }
