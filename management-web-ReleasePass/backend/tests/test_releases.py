from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from submission_support import signed_submission

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.models.inventory import Artifact, Device, Environment
from app.services.accounts import passwords


def test_request_permissions_revision_and_replay(
    database: tuple[Settings, Engine],
    tmp_path: Path,
) -> None:
    settings, engine = database
    settings.apk_storage_dir = tmp_path
    with Session(engine, expire_on_commit=False) as db, db.begin():
        pass_hash = passwords.hash("release-test")
        project = Project(name="Test")
        users = {
            username: User(username=username, password_hash=pass_hash)
            for username in ("developer", "approver", "other", "outsider")
        }
        db.add_all([project, *users.values()])
        db.flush()
        for username, role in (
            ("developer", Role.DEVELOPER),
            ("approver", Role.APPROVER),
            ("other", Role.DEVELOPER),
            ("other", Role.APPROVER),
        ):
            db.add(Membership(project_id=project.id, user_id=users[username].id, role=role))
        environment = Environment(project_id=project.id, name="staging")
        artifact = Artifact(
            project_id=project.id,
            uploaded_by=users["developer"].id,
            created_at=1,
            sha256="a" * 64,
            certificate_sha256="b" * 64,
            size=20,
            package_name="com.test",
            version_code="1",
            version_name="1.0",
            permissions=[],
        )
        db.add_all([environment, artifact])
        db.flush()
        device = Device(environment_id=environment.id, name="Demo", serial="emulator-5554")
        db.add(device)
    with TestClient(create_app(settings)) as client:
        tokens = {}
        for username in users:
            login = client.post(
                "/auth/login", json={"username": username, "password": "release-test"}
            )
            assert login.status_code == 200
            tokens[username] = f"Bearer {login.json()['token']}"

        def headers(username: str, key: str = "test-key") -> dict[str, str]:
            return {"Authorization": tokens[username], "Idempotency-Key": key}

        body = {
            "project_id": project.id,
            "environment_id": environment.id,
            "artifact_id": artifact.id,
            "device_id": device.id,
            "approver_id": users["approver"].id,
            "reason": "Release",
        }
        for username, code in (
            ("developer", "SELF_APPROVAL_FORBIDDEN"),
            ("outsider", "APPROVER_MISMATCH"),
        ):
            denied = client.post(
                "/release-requests",
                headers=headers("developer"),
                json={**body, "approver_id": users[username].id},
            )
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == code
        response = client.post("/release-requests", headers=headers("developer"), json=body)
        assert response.status_code == 200, response.text
        release = response.json()
        assert (
            client.post(
                "/release-requests",
                headers=headers("developer"),
                json=body,
            ).json()
            == release
        )
        assert (
            len(
                client.get(
                    "/release-requests",
                    headers=headers("developer"),
                    params={"project_id": project.id},
                ).json()
            )
            == 1
        )
        path = f"/release-requests/{release['id']}"
        assert client.get(path, headers=headers("outsider")).status_code == 403
        denied_edit = client.put(path, headers=headers("other"), json={**body, "revision": 1})
        assert denied_edit.status_code == 403
        edit = client.put(path, headers=headers("developer"), json={**body, "revision": 1})
        assert edit.status_code == 200
        proof = signed_submission(client, engine, headers("developer"), release["id"], 2)
        submit = client.post(
            f"{path}/submit", headers=headers("developer"), json={**proof, "revision": 1},
        )
        assert submit.status_code == 409
        assert submit.json()["error"]["code"] == "VERSION_CONFLICT"
        submit = client.post(f"{path}/submit", headers=headers("developer"), json=proof)
        assert submit.status_code == 200, submit.text
        assert submit.json()["status"] == "PENDING_APPROVAL"
        denied_edit = client.put(
            path,
            headers=headers("developer", "new-edit-key"),
            json={**body, "revision": 2},
        )
        assert denied_edit.status_code == 409
        assert denied_edit.json()["error"]["code"] == "INVALID_STATE"
        reject = {"revision": 2, "reason": "Not ready"}
        denied = client.post(f"{path}/reject", headers=headers("other"), json=reject)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "APPROVER_MISMATCH"
        accepted = client.post(f"{path}/reject", headers=headers("approver"), json=reject)
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "REJECTED"
