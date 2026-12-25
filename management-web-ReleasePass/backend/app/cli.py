import argparse
import json
from getpass import getpass
from hashlib import sha256
from secrets import token_urlsafe
from time import time
from uuid import uuid4

from sqlalchemy import select, text, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.models.accounts import LoginSession, Membership, Project, Role, User
from app.models.foundation import MaintenanceState
from app.models.inventory import Device, Environment, Runner
from app.models.quota import QuotaControl
from app.security.tokens import token_hash
from app.services.accounts import passwords
from app.services.audit import record_audit
from app.services.maintenance import set_maintenance
from app.services.release_controls import invalidate_project_rounds

SEED_USERS = (
    ("admin", True, ()),
    ("dev1", False, ((0, Role.DEVELOPER),)),
    ("appr1", False, ((0, Role.APPROVER),)),
    ("appr2", False, ((0, Role.APPROVER),)),
    ("dev_appr", False, ((0, Role.DEVELOPER), (0, Role.APPROVER))),
    ("multi1", False, ((0, Role.DEVELOPER), (1, Role.APPROVER))),
    ("admin_appr", True, ((0, Role.APPROVER),)),
)


def seed_dev(session: Session, settings: Settings) -> None:
    if settings.app_env != "dev" or settings.dev_seed_password is None:
        raise SystemExit("seed-dev requires APP_ENV=dev and DEV_SEED_PASSWORD.")
    projects = []
    for name in ("P1-Demo", "P2-Other"):
        project = session.scalar(select(Project).where(Project.name == name).order_by(Project.id))
        if project is None:
            project = Project(name=name)
            session.add(project)
            session.flush()
        projects.append(project)
        environment = session.scalar(
            select(Environment).where(
                Environment.project_id == project.id, Environment.name == "staging"
            )
        )
        if environment is None:
            environment = Environment(project_id=project.id, name="staging")
            session.add(environment)
            session.flush()
        device = session.scalar(
            select(Device).where(
                Device.environment_id == environment.id,
                Device.serial == "emulator-5554",
            )
        )
        if device is None:
            runner = Runner(
                name=f"{name}-runner",
                token_hash=token_hash(token_urlsafe(32)),
                created_at=int(time()),
            )
            session.add(runner)
            session.flush()
            session.add(
                Device(
                    environment_id=environment.id,
                    runner_id=runner.id,
                    name="emulator-5554",
                    serial="emulator-5554",
                )
            )
    for username, is_admin, roles in SEED_USERS:
        user = session.scalar(select(User).where(User.username == username))
        if user is None:
            user = User(
                username=username,
                is_admin=is_admin,
                password_hash=passwords.hash(settings.dev_seed_password.get_secret_value()),
            )
            session.add(user)
            session.flush()
        for index, role in roles:
            project_id = projects[index].id
            if session.get(Membership, (project_id, user.id, role)) is None:
                session.add(Membership(project_id=project_id, user_id=user.id, role=role))


def main() -> None:
    parser = argparse.ArgumentParser()
    subcommands = parser.add_subparsers(dest="command", required=True)
    maintenance = subcommands.add_parser("maintenance")
    maintenance.add_argument("state", choices=["on", "off"])
    subcommands.add_parser("seed-dev")
    subcommands.add_parser("backup-info")
    subcommands.add_parser("require-reconciliation")
    create_admin = subcommands.add_parser("create-admin")
    create_admin.add_argument("username")
    args = parser.parse_args()
    settings = Settings()
    engine = make_engine(settings)
    try:
        with Session(engine) as session, session.begin():
            payload: dict[str, object] = {}
            if args.command == "backup-info":
                url = make_url(settings.database_url)
                if (url.host, url.port or 5432, url.database, url.username) != (
                    "127.0.0.1",
                    5432,
                    "releasepass",
                    "releasepass",
                ):
                    parser.error("Backup scripts require the local Docker Compose database.")
                print(
                    json.dumps(
                        {
                            "apk_storage_dir": str(settings.apk_storage_dir),
                            "alembic_revision": session.scalar(
                                text("SELECT version_num FROM alembic_version")
                            ),
                            "audit_key_fingerprint": sha256(settings.audit_key_bytes).hexdigest(),
                            "maintenance": session.get_one(MaintenanceState, 1).enabled,
                            "app_env": settings.app_env,
                            "token_ttl_seconds": settings.token_ttl_seconds,
                            "approval_ttl_seconds": settings.approval_ttl_seconds,
                            "deployment_timeout_seconds": settings.deployment_timeout_seconds,
                            "max_apk_bytes": settings.max_apk_bytes,
                        }
                    )
                )
                return
            if args.command == "maintenance":
                enabled = args.state == "on"
                set_maintenance(session, enabled)
                action, entity_type, entity_id = "maintenance.set", "maintenance", "1"
                payload = {"enabled": enabled}
            elif args.command == "require-reconciliation":
                state = session.get_one(MaintenanceState, 1, with_for_update=True)
                if not state.enabled:
                    parser.error("Enable maintenance before marking a restored database.")
                control = session.get_one(QuotaControl, 1, with_for_update=True)
                control.reconciliation_required = True
                control.version += 1
                session.execute(
                    update(LoginSession)
                    .where(
                        LoginSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=int(time()))
                )
                for project in session.scalars(
                    select(Project).order_by(Project.id).with_for_update()
                ):
                    invalidate_project_rounds(session, project.id)
                action, entity_type, entity_id = "quota.restore", "quota_control", "1"
                payload = {"version": control.version}
            elif args.command == "seed-dev":
                seed_dev(session, settings)
                action, entity_type, entity_id = "dev.seed", "system", "seed-dev"
            else:
                username = args.username.strip()
                if not 1 <= len(username) <= 128:
                    parser.error("Username must contain 1 to 128 characters.")
                if session.scalar(select(User.id).where(User.username == username)) is not None:
                    parser.error("Username already exists.")
                password = getpass()
                if not 1 <= len(password) <= 1024:
                    parser.error("Password must contain 1 to 1024 characters.")
                user = User(
                    username=username, is_admin=True, password_hash=passwords.hash(password)
                )
                session.add(user)
                session.flush()
                action, entity_type, entity_id = "admin.create", "user", user.id
            record_audit(
                session,
                settings.audit_key_bytes,
                actor="system:cli",
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                correlation_id=str(uuid4()),
                payload=payload,
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
