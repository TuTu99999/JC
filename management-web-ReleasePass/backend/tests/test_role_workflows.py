from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from submission_support import signed_submission

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.models.foundation import AuditEvent
from app.models.inventory import Artifact, Device, Environment, Runner
from app.models.releases import Deployment, DeploymentStatus
from app.services.accounts import passwords

PASSWORD = "initial-password"


def login(client: TestClient, username: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}", "Idempotency-Key": "http-test"}


@pytest.fixture
def api(
    database: tuple[Settings, Engine],
    tmp_path: Path,
) -> Iterator[tuple[TestClient, Engine, dict[str, str], dict[str, str]]]:
    settings, engine = database
    settings.apk_storage_dir = tmp_path
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash(PASSWORD)
        users = {
            name: User(username=name, password_hash=hashed, is_admin=name == "admin")
            for name in ("admin", "developer", "reviewer", "outsider")
        }
        users["disabled"] = User(username="disabled", password_hash=hashed, active=False)
        project = Project(name="Test project")
        db.add_all([project, *users.values()])
        db.flush()
        db.add_all(
            [
                Membership(
                    project_id=project.id, user_id=users["developer"].id, role=Role.DEVELOPER
                ),
                Membership(project_id=project.id, user_id=users["reviewer"].id, role=Role.APPROVER),
            ]
        )
        environment = Environment(project_id=project.id, name="staging")
        runner = Runner(name="Runner", token_hash=b"x" * 32, created_at=1)
        artifacts = [
            Artifact(
                project_id=project.id,
                uploaded_by=users["developer"].id,
                created_at=index,
                sha256=str(index) * 64,
                certificate_sha256="b" * 64,
                size=20,
                package_name="com.releasepass",
                version_name=f"{index}.0",
                version_code="9007199254740993",
                permissions=[],
            )
            for index in (1, 2)
        ]
        db.add_all([environment, runner, *artifacts])
        db.flush()
        device = Device(environment_id=environment.id, name="Demo", serial="emulator-5554")
        db.add(device)
        db.flush()
        draft = {
            "project_id": project.id,
            "environment_id": environment.id,
            "device_id": device.id,
            "artifact_id": artifacts[0].id,
            "approver_id": users["reviewer"].id,
            "reason": "Test",
        }
        ids = {
            "other_artifact": artifacts[1].id,
            "runner": runner.id,
            "developer": users["developer"].id,
            "reviewer": users["reviewer"].id,
        }
    (tmp_path / ("2" * 64 + ".apk")).write_bytes(b"retained")
    with TestClient(create_app(settings)) as client:
        yield client, engine, draft, ids


def test_change_password_replay_audit_and_sessions(api) -> None:
    client, engine, _, _ = api
    current = login(client, "developer")
    other = login(client, "developer")
    endpoint = "/auth/change-password"
    body = {"current_password": PASSWORD, "new_password": "replacement-password"}
    assert (
        client.post(endpoint, headers=current, json={**body, "new_password": "short"}).status_code
        == 422
    )
    assert (
        client.post(endpoint, headers=current, json={**body, "new_password": PASSWORD}).status_code
        == 422
    )
    denied = client.post(endpoint, headers=current, json={**body, "current_password": "wrong"})
    assert denied.status_code == 400
    assert denied.json()["error"]["code"] == "PASSWORD_INVALID"
    assert client.post(endpoint, headers=current, json=body).status_code == 204
    assert client.post(endpoint, headers=current, json=body).status_code == 204
    conflict = client.post(
        endpoint, headers=current, json={**body, "new_password": "another-password"}
    )
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
    assert client.get("/me", headers=other).status_code == 401
    assert client.get("/me", headers=current).status_code == 200
    assert (
        client.post("/auth/login", json={"username": "developer", "password": PASSWORD}).status_code
        == 401
    )
    login(client, "developer", body["new_password"])
    with Session(engine) as db:
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "auth.change_password")
        ).all()
        assert len(events) == 1


def test_change_password_rate_limit(api) -> None:
    client, _, _, _ = api
    headers = login(client, "developer")
    body = {"current_password": "wrong", "new_password": "replacement-password"}
    for _ in range(5):
        assert client.post("/auth/change-password", headers=headers, json=body).status_code == 400
    limited = client.post("/auth/change-password", headers=headers, json=body)
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "LOGIN_RATE_LIMITED"
    assert 0 < int(limited.headers["Retry-After"]) <= 900


def test_admin_user_details_and_filters(api) -> None:
    client, _, draft, ids = api
    admin = login(client, "admin")
    developer = login(client, "developer")
    endpoint = f"/users/{ids['developer']}"
    assert client.get(endpoint, headers=developer).status_code == 403
    detail = client.get(endpoint, headers=admin).json()
    assert detail["memberships"] == [
        {
            "project_id": draft["project_id"],
            "project_name": "Test project",
            "role": "DEVELOPER",
        }
    ]
    assert detail["has_active_card"] is False
    assert [
        user["username"]
        for user in client.get(
            "/users",
            headers=admin,
            params={"query": "DIS", "active": False},
        ).json()
    ] == ["disabled"]
    assert [
        user["username"]
        for user in client.get(
            "/users",
            headers=admin,
            params={"active": True, "limit": 1, "offset": 1},
        ).json()
    ] == ["developer"]


def test_artifact_archive_restore_and_request_guards(api) -> None:
    client, engine, draft, ids = api
    developer = login(client, "developer")
    reviewer = login(client, "reviewer")
    outsider = login(client, "outsider")
    admin = login(client, "admin")
    artifact = ids["other_artifact"]
    endpoint = f"/artifacts/{artifact}"
    listing = f"/projects/{draft['project_id']}/artifacts"
    assert client.get(listing, headers=outsider).status_code == 403
    assert (
        client.get(listing, headers=developer, params={"limit": 1, "offset": 1}).json()[0]["id"]
        == draft["artifact_id"]
    )
    reason = {"reason": "Retired"}
    assert client.post(f"{endpoint}/archive", headers=reviewer, json=reason).status_code == 403
    assert client.post(f"{endpoint}/archive", headers=outsider, json=reason).status_code == 403
    archive = client.post(f"{endpoint}/archive", headers=developer, json=reason)
    assert archive.status_code == 200, archive.text
    assert archive.json()["archived_by"] == ids["developer"]
    assert archive.json()["archive_reason"] == "Retired"
    assert isinstance(archive.json()["archived_at"], int)
    assert (
        client.post(f"{endpoint}/archive", headers=developer, json=reason).json() == archive.json()
    )
    assert [item["id"] for item in client.get(listing, headers=developer).json()] == [
        draft["artifact_id"]
    ]
    assert len(client.get(listing, headers=admin, params={"include_archived": True}).json()) == 2
    assert client.get(f"{endpoint}/download", headers=developer).content == b"retained"
    candidate = {**draft, "artifact_id": artifact}
    blocked_create = client.post("/release-requests", headers=developer, json=candidate)
    assert blocked_create.status_code == 409
    assert blocked_create.json()["error"]["code"] == "ARTIFACT_ARCHIVED"
    created = client.post("/release-requests", headers=developer, json=draft)
    assert created.status_code == 200, created.text
    blocked_update = client.put(
        f"/release-requests/{created.json()['id']}",
        headers=developer,
        json={**candidate, "revision": 1},
    )
    assert blocked_update.status_code == 409
    assert blocked_update.json()["error"]["code"] == "ARTIFACT_ARCHIVED"
    assert client.post(f"{endpoint}/restore", headers=reviewer, json=reason).status_code == 403
    stale = client.post(
        f"{endpoint}/restore",
        headers=admin,
        json={**reason, "expected_version": 1},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"
    restore = client.post(f"{endpoint}/restore", headers=admin, json=reason)
    assert restore.status_code == 200, restore.text
    assert restore.json()["archived_at"] is None
    assert client.post(f"{endpoint}/restore", headers=admin, json=reason).json() == restore.json()
    in_use = client.post(f"/artifacts/{draft['artifact_id']}/archive", headers=admin, json=reason)
    assert in_use.status_code == 409
    assert in_use.json()["error"]["code"] == "ARTIFACT_IN_USE"
    with Session(engine) as db:
        events = db.scalars(
            select(AuditEvent.action)
            .where(AuditEvent.entity_id == artifact)
            .order_by(AuditEvent.action)
        ).all()
        assert events == ["artifact.archive", "artifact.restore"]


def test_release_and_deployment_lists(api) -> None:
    client, engine, draft, ids = api
    developer = login(client, "developer")
    reviewer = login(client, "reviewer")
    outsider = login(client, "outsider")
    admin = login(client, "admin")
    first = client.post("/release-requests", headers=developer, json=draft).json()
    second = client.post(
        "/v2/release-requests",
        headers=developer,
        json={
            **{key: value for key, value in draft.items() if key != "approver_id"},
            "artifact_id": ids["other_artifact"],
            "approver_ids": [ids["reviewer"]],
        },
    ).json()
    submitted = client.post(
        f"/release-requests/{first['id']}/submit",
        headers=developer,
        json=signed_submission(client, engine, developer, first["id"]),
    )
    assert submitted.status_code == 200, submitted.text
    params = {"project_id": draft["project_id"]}
    endpoint = "/v2/release-requests"
    assert client.get(endpoint, headers=outsider, params=params).status_code == 403
    page = client.get(
        endpoint,
        headers=reviewer,
        params={
            **params,
            "assigned_to_me": True,
            "status": ["DRAFT", "PENDING_APPROVAL"],
            "q": "releasePASS",
            "limit": 1,
            "offset": 1,
        },
    ).json()
    assert page["total"] == 2
    assert len(page["items"]) == 1
    page = client.get(
        endpoint,
        headers=developer,
        params={
            **params,
            "mine": True,
            "status": "DRAFT",
            "q": "2.0",
        },
    ).json()
    assert page["total"] == 1
    assert page["items"][0]["id"] == second["id"]
    assert (
        client.get(endpoint, headers=reviewer, params={**params, "mine": True}).json()["total"] == 0
    )
    assert isinstance(client.get("/release-requests", headers=admin, params=params).json(), list)
    with Session(engine) as db, db.begin():
        for request, status, prepared_at in (
            (first, DeploymentStatus.PREPARED, 10),
            (second, DeploymentStatus.CANCELLED, 20),
        ):
            db.add(
                Deployment(
                    request_id=request["id"],
                    device_id=draft["device_id"],
                    runner_id=ids["runner"],
                    prepared_by=ids["reviewer"],
                    status=status,
                    prepared_at=prepared_at,
                )
            )
    endpoint = "/deployments"
    assert client.get(endpoint, headers=outsider, params=params).status_code == 403
    page = client.get(
        endpoint,
        headers=reviewer,
        params={
            **params,
            "prepared_by_me": True,
            "limit": 1,
            "offset": 1,
        },
    ).json()
    assert len(page) == 1
    assert page[0]["status"] == "PREPARED"
    assert page[0]["prepared_at"] == 10
    assert page[0]["device_name"] == "Demo"
    assert page[0]["prepared_by_username"] == "reviewer"
    assert page[0]["artifact"] == {
        "package_name": "com.releasepass",
        "version_name": "1.0",
        "version_code": "9007199254740993",
    }
    assert (
        len(client.get(endpoint, headers=admin, params={**params, "status": "CANCELLED"}).json())
        == 1
    )
    assert (
        client.get(endpoint, headers=developer, params={**params, "prepared_by_me": True}).json()
        == []
    )
