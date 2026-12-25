import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from time import time
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import SecretStr
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from submission_support import signed_submission
from test_approvals import completion_body

from app.cli import seed_dev
from app.config import Settings
from app.main import create_app
from app.models.accounts import Project, User
from app.models.cards import Card, CardKey, CardStatus
from app.models.inventory import ApkPolicy, Artifact, Device, Environment, Runner
from app.security.tokens import token_hash

APK_DIR = Path(__file__).parent / "fixtures" / "apk"
APK_V1, APK_V2, _ = json.loads((APK_DIR / "fixtures.json").read_text())
APK_POLICY = {key: APK_V1[key] for key in ("package_name", "certificate_sha256")}
PASSWORD = "permission-matrix-test"
RUNNER_TOKEN = "matrix-runner-token"
REASON = {"reason": "Permission matrix"}
REVISION = {"revision": 1}
VERSION = {"expected_version": 1}


def assert_status(response: Response, status: int) -> dict:
    assert response.status_code == status, response.text
    return response.json() if response.content else {}


@dataclass
class Seeded:
    client: TestClient
    engine: Engine
    users: dict[str, str]
    projects: dict[str, str]
    environment: str
    device: str
    runner: str
    artifact: str
    card: str
    signing_key: ec.EllipticCurvePrivateKey
    tokens: dict[str, str] = field(default_factory=dict)

    @property
    def project(self) -> str:
        return self.projects["P1-Demo"]

    def send(
        self, user: str, method: str, path: str, body: dict | None = None, **kwargs
    ) -> Response:
        if user not in self.tokens:
            login = self.client.post("/auth/login", json={"username": user, "password": PASSWORD})
            self.tokens[user] = assert_status(login, 200)["token"]
        headers = {
            "Authorization": f"Bearer {self.tokens[user]}",
            "Idempotency-Key": str(uuid4()),
            **kwargs.pop("headers", {}),
        }
        return self.client.request(method, path, headers=headers, json=body, **kwargs)

    def draft(self) -> dict:
        return {
            "project_id": self.project,
            "environment_id": self.environment,
            "device_id": self.device,
            "artifact_id": self.artifact,
            "approver_id": self.users["appr1"],
            **REASON,
        }

    def submission(self, release: str, requester: str = "dev1") -> dict:
        self.send(requester, "GET", "/me")
        return signed_submission(self.client, self.engine, {
            "Authorization": "Bearer " + self.tokens[requester],
        }, release)

    def release(self, requester: str = "dev1", *, submit: bool = False, group: bool = False) -> str:
        body = self.draft()
        path = "/release-requests"
        if group:
            body["approver_ids"] = [body.pop("approver_id")]
            path = "/v2/release-requests"
        release = assert_status(self.send(requester, "POST", path, body), 200)["id"]
        if submit:
            assert_status(
                self.send(requester, "POST", f"/release-requests/{release}/submit",
                          self.submission(release, requester)), 200
            )
        return release

    def approval(self, release: str, *, group: bool = False) -> dict:
        comparison = self.send("appr1", "GET", f"/release-requests/{release}/comparison")
        body = self.challenge_body(assert_status(comparison, 200)["comparison_version"])
        prefix = "/v2" if group else ""
        challenge = assert_status(
            self.send(
                "appr1", "POST", f"{prefix}/release-requests/{release}/signing-challenges", body
            ),
            200,
        )
        approval = assert_status(
            self.send(
                "appr1",
                "POST",
                f"/signing-challenges/{challenge['id']}/complete",
                completion_body(challenge, self.signing_key),
            ),
            200,
        )
        if group:
            approval["approval_group_id"] = challenge["descriptor"]["approval_group_id"]
        return approval

    def challenge_body(self, comparison_version: str) -> dict:
        return {
            **REVISION,
            "card_id": self.card,
            "comparison_version": comparison_version,
            "comparison_ack": True,
        }

    def prepare(self, user: str, approval: dict, *, group: bool = False) -> Response:
        if group:
            path = "/v2/deployments/prepare"
            body = {"approval_group_id": approval["approval_group_id"]}
        else:
            path = "/deployments/prepare"
            body = {"approval_id": approval["id"]}
        return self.send(user, "POST", path, {**body, "runner_id": self.runner})

    def commit(self, user: str, job_id: str) -> Response:
        return self.send(
            user, "POST", f"/runner/jobs/{job_id}/commit", headers={"X-Runner-Token": RUNNER_TOKEN}
        )

    def grant(self) -> dict:
        return {**REASON, "amount": "2", "claim_expires_at": int(time()) + 300}


@pytest.fixture
def seeded(database: tuple[Settings, Engine], tmp_path: Path) -> Iterator[Seeded]:
    settings, engine = database
    settings.apk_storage_dir = tmp_path
    seed_settings = settings.model_copy(
        update={"app_env": "dev", "dev_seed_password": SecretStr(PASSWORD)}
    )
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    now = int(time())
    with Session(engine, expire_on_commit=False) as db, db.begin():
        seed_dev(db, seed_settings)
        users = dict(db.execute(select(User.username, User.id)).all())
        projects = dict(db.execute(select(Project.name, Project.id)).all())
        project = projects["P1-Demo"]
        environment = db.scalars(select(Environment).where(Environment.project_id == project)).one()
        device = db.scalars(select(Device).where(Device.environment_id == environment.id)).one()
        assert device.runner_id is not None
        runner = db.get_one(Runner, device.runner_id)
        runner.token_hash = token_hash(RUNNER_TOKEN)
        artifact = Artifact(
            project_id=project,
            uploaded_by=users["dev1"],
            created_at=now,
            **{k: v for k, v in APK_V1.items() if k not in {"file", "signing_key"}},
        )
        card = Card(
            owner_id=users["appr1"],
            status=CardStatus.ACTIVE,
            quota_balance="1",
            pin_changed_at=now,
            pin_expires_at=now + 3600,
            key_validity_days=365,
            pin_validity_days=180,
        )
        db.add_all([artifact, card, ApkPolicy(project_id=project, **APK_POLICY)])
        db.flush()

        db.add(
            CardKey(
                card_id=card.id,
                key_version=1,
                public_key_hex=public.hex(),
                fingerprint=sha256(public).hexdigest(),
                valid_from=now,
                expires_at=now + 3600,
            )
        )
    (tmp_path / f"{artifact.sha256}.apk").write_bytes((APK_DIR / APK_V1["file"]).read_bytes())
    with TestClient(create_app(settings)) as client:
        yield Seeded(
            client,
            engine,
            users,
            projects,
            environment.id,
            device.id,
            runner.id,
            artifact.id,
            card.id,
            key,
        )


ADMINS = {"admin", "admin_appr"}
DEVELOPERS = {"dev1", "dev_appr", "multi1"}
APPROVERS = {"appr1", "appr2", "dev_appr", "admin_appr"}
ASSIGNED = {"appr1"}


@pytest.mark.parametrize(
    "user", ["admin", "dev1", "appr1", "appr2", "dev_appr", "multi1", "admin_appr"]
)
@pytest.mark.parametrize(
    ("endpoint", "allowed", "success"),
    [
        ("members-add", ADMINS, 200),
        ("members-remove", ADMINS, 204),
        ("apk-policy", ADMINS, 200),
        ("environments", ADMINS, 200),
        ("devices", ADMINS, 200),
        ("runners", ADMINS, 200),
        ("runner-binding", ADMINS, 200),
        ("approval-policy", ADMINS, 200),
        ("freeze", ADMINS, 200),
        ("upload", DEVELOPERS, 200),
        ("archive", {*ADMINS, "dev1"}, 200),
        ("release-create", DEVELOPERS, 200),
        ("release-update", DEVELOPERS, 200),
        ("release-submit", DEVELOPERS, 200),
        ("release-withdraw", DEVELOPERS, 200),
        ("release-reject", ASSIGNED, 200),
        ("signing-challenges", ASSIGNED, 200),
        ("prepare-v1", APPROVERS, 200),
        ("prepare-v2", APPROVERS, 200),
        ("runner-commit", ASSIGNED, 200),
        ("emergency-revoke", ADMINS, 200),
        ("mark-unknown", ADMINS, 200),
        ("card-enrollment", ADMINS, 200),
        ("card-revoke", ADMINS, 200),
        ("audit-events", ADMINS, 200),
    ],
    ids=lambda value: value if isinstance(value, str) else None,
)
def test_permission_matrix(
    seeded: Seeded, user: str, endpoint: str, allowed: set[str], success: int
) -> None:
    response = exercise_endpoint(seeded, user, endpoint)
    assert_status(response, success if user in allowed else 403)


def exercise_endpoint(data: Seeded, user: str, endpoint: str) -> Response:
    project = f"/projects/{data.project}"
    card = f"/cards/{data.card}"
    routes = {
        "members-add": (
            "POST",
            f"{project}/members",
            {"user_id": data.users["appr2"], "role": "DEVELOPER"},
        ),
        "members-remove": ("DELETE", f"{project}/members/{data.users['appr2']}/APPROVER", None),
        "apk-policy": ("PUT", f"{project}/apk-policy", {**APK_POLICY, **VERSION}),
        "environments": ("POST", f"{project}/environments", {"name": "production"}),
        "devices": (
            "POST",
            f"/environments/{data.environment}/devices",
            {"name": "test", "serial": "emulator-5556"},
        ),
        "runners": ("POST", "/runners", {"name": "second runner"}),
        "runner-binding": ("POST", f"/devices/{data.device}/runner", {"runner_id": data.runner}),
        "approval-policy": ("PUT", f"{project}/approval-policy", {**VERSION, "environments": []}),
        "freeze": ("POST", f"{project}/freeze", {**VERSION, **REASON}),
        "archive": ("POST", f"/artifacts/{data.artifact}/archive", REASON),
        "release-create": ("POST", "/release-requests", data.draft()),
        "card-enrollment": (
            "POST",
            "/cards/enrollments",
            {"user_id": data.users["appr2"], "key_validity_days": 365, "pin_validity_days": 180},
        ),
        "card-revoke": ("POST", f"{card}/revoke", REASON),
        "quota-create": ("POST", f"{card}/quota-grants", data.grant()),
        "audit-events": ("GET", "/audit-events", None),
    }
    if endpoint in routes:
        return data.send(user, *routes[endpoint])
    if endpoint == "upload":
        return data.send(
            user,
            "POST",
            f"/artifacts?project_id={data.project}",
            content=(APK_DIR / APK_V2["file"]).read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        )
    if endpoint in {"release-update", "release-submit", "release-withdraw"}:
        requester = user if user in DEVELOPERS else 'dev1'
        release_id = data.release(requester)
        release = f"/release-requests/{release_id}"
        if endpoint == "release-update":
            return data.send(user, "PUT", release, {**data.draft(), **REVISION})
        body = data.submission(release_id, requester) if endpoint == "release-submit" else REVISION
        return data.send(user, "POST", f"{release}/{endpoint.removeprefix('release-')}", body)
    if endpoint in {"release-reject", "signing-challenges"}:
        release = f"/release-requests/{data.release(submit=True)}"
        if endpoint == "release-reject":
            return data.send(user, "POST", f"{release}/reject", {**REVISION, **REASON})
        comparison = assert_status(data.send("appr1", "GET", f"{release}/comparison"), 200)
        return data.send(
            user,
            "POST",
            f"{release}/signing-challenges",
            data.challenge_body(comparison["comparison_version"]),
        )
    if endpoint in {"quota-cancel", "quota-claim"}:
        grant = assert_status(data.send("admin", "POST", f"{card}/quota-grants", data.grant()), 200)
        path = f"/quota-grants/{grant['id']}/{endpoint.removeprefix('quota-')}"
        body = {**VERSION, **REASON} if endpoint == "quota-cancel" else {"card_id": data.card}
        return data.send(user, "POST", path, body)

    group = endpoint == "prepare-v2"
    approval = data.approval(data.release(submit=True, group=group), group=group)
    if endpoint in {"prepare-v1", "prepare-v2"}:
        return data.prepare(user, approval, group=group)
    if endpoint == "emergency-revoke":
        return data.send(user, "POST", f"/approvals/{approval['id']}/emergency-revoke", REASON)
    job = assert_status(data.prepare("appr1", approval), 200)["id"]
    if endpoint == "runner-commit":
        return data.commit(user, job)
    if endpoint == "mark-unknown":
        assert_status(data.commit("appr1", job), 200)
        return data.send(user, "POST", f"/deployments/{job}/mark-unknown", REASON)
    raise AssertionError(endpoint)


def test_me_capabilities_follow_project_memberships(seeded: Seeded) -> None:
    stages = {}
    read = {"project.read", "history.export", "diagnostics.read"}
    develop = {
        "artifact.upload",
        "artifact.archive_own",
        "request.manage_own",
        "diagnostics.create",
    }
    approve = {"request.review", "deployment.prepare", "deployment.run_own", "diagnostics.create"}
    system = {
        "admin.users",
        "admin.projects",
        "admin.environments",
        "admin.cards",
        "admin.release_control",
        "admin.audit",
        "admin.emergency_revoke",
        "admin.mark_unknown",
    }
    for name, role in [("Test Blue", "DEVELOPER"), ("Test Green", "APPROVER")]:
        project = assert_status(seeded.send("admin", "POST", "/projects", {"name": name}), 200)
        stages[name] = project["id"]
        assert_status(
            seeded.send(
                "admin",
                "POST",
                f"/projects/{project['id']}/members",
                {"user_id": seeded.users["multi1"], "role": role},
            ),
            200,
        )

    multi = assert_status(seeded.send("multi1", "GET", "/me"), 200)
    assert multi["system_capabilities"] == []
    assert {row["project_name"]: row["project_id"] for row in multi["projects"]} == {
        **seeded.projects,
        **stages,
    }
    for row in multi["projects"]:
        developer = row["project_name"] in {"P1-Demo", "Test Blue"}
        assert row["roles"] == (["DEVELOPER"] if developer else ["APPROVER"])
        assert set(row["capabilities"]) == read | (develop if developer else approve)
    assert multi["memberships"] == [
        {
            "project_id": row["project_id"],
            "project_name": row["project_name"],
            "role": row["roles"][0],
        }
        for row in multi["projects"]
    ]

    for user in ADMINS:
        me = assert_status(seeded.send(user, "GET", "/me"), 200)
        assert set(me["system_capabilities"]) == system
        assert {row["project_id"] for row in me["projects"]} == set(seeded.projects.values()) | set(
            stages.values()
        )
        for row in me["projects"]:
            member = user == "admin_appr" and row["project_id"] == seeded.project
            assert row["roles"] == (["APPROVER"] if member else [])
            assert set(row["capabilities"]) == read | (approve if member else set())
        assert len(me["memberships"]) == (1 if user == "admin_appr" else 0)

    dual = assert_status(seeded.send("dev_appr", "GET", "/me"), 200)["projects"]
    assert len(dual) == 1
    assert set(dual[0]["roles"]) == {"DEVELOPER", "APPROVER"}
    assert set(dual[0]["capabilities"]) == read | develop | approve
    other_project = seeded.projects["P2-Other"]
    assert_status(seeded.send("dev1", "GET", f"/projects/{other_project}/members"), 403)


@pytest.mark.parametrize("group", [False, True], ids=["v1", "v2"])
def test_requester_cannot_review_or_prepare(seeded: Seeded, group: bool) -> None:
    release = seeded.release("dev_appr", submit=True, group=group)
    request_path = f"/release-requests/{release}"
    sign_path = f"{'/v2' if group else ''}{request_path}/signing-challenges"
    comparison = assert_status(seeded.send("dev_appr", "GET", f"{request_path}/comparison"), 200)
    body = seeded.challenge_body(comparison["comparison_version"])
    rejected = seeded.send("dev_appr", "POST", f"{request_path}/reject", {**REVISION, **REASON})
    assert assert_status(rejected, 403)["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"
    signed = seeded.send("dev_appr", "POST", sign_path, body)
    assert assert_status(signed, 403)["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"
    approval = seeded.approval(release, group=group)
    prepared = seeded.prepare("dev_appr", approval, group=group)
    assert assert_status(prepared, 403)["error"]["code"] == "SELF_DEPLOY_FORBIDDEN"
    job = assert_status(seeded.prepare("appr2", approval, group=group), 200)
    assert job["prepared_by"] == seeded.users["appr2"]
    assert assert_status(seeded.commit("appr2", job["id"]), 200)["status"] == "STARTED"


@pytest.mark.parametrize("group", [False, True], ids=["v1", "v2"])
def test_commit_requires_current_preparer(seeded: Seeded, group: bool) -> None:
    approval = seeded.approval(seeded.release(submit=True, group=group), group=group)
    job = assert_status(seeded.prepare("appr2", approval, group=group), 200)["id"]
    for other_user in ("appr1", "admin", "dev1"):
        denied = seeded.commit(other_user, job)
        assert assert_status(denied, 403)["error"]["code"] == "PREPARER_MISMATCH"

    member = f"/projects/{seeded.project}/members/{seeded.users['appr2']}/APPROVER"
    assert_status(seeded.send("admin", "DELETE", member), 204)
    assert assert_status(seeded.commit("appr2", job), 403)["error"]["code"] == "FORBIDDEN"
    assert_status(
        seeded.send(
            "admin",
            "POST",
            f"/projects/{seeded.project}/members",
            {"user_id": seeded.users["appr2"], "role": "APPROVER"},
        ),
        200,
    )
    assert_status(
        seeded.send(
            "admin",
            "POST",
            f"/users/{seeded.users['appr2']}/state",
            {"active": False},
        ),
        200,
    )
    assert assert_status(seeded.commit("appr2", job), 401)["error"]["code"] == "AUTH_INVALID"
    assert (
        assert_status(seeded.send("admin", "GET", f"/deployments/{job}"), 200)["status"]
        == "PREPARED"
    )


def test_card_ownership_does_not_replace_approver_membership_for_signing(seeded: Seeded) -> None:
    with seeded.engine.begin() as conn:
        conn.execute(
            update(Card).where(Card.id == seeded.card).values(owner_id=seeded.users["admin"])
        )
    release = seeded.release(submit=True)
    response = seeded.send(
        "admin",
        "POST",
        f"/release-requests/{release}/signing-challenges",
        {
            "card_id": seeded.card,
            "revision": 1,
            "comparison_ack": True,
            "comparison_version": "0" * 64,
        },
    )
    assert_status(response, 403)


def test_deployment_does_not_depend_on_obsolete_quota_control(seeded: Seeded) -> None:
    from app.models.quota import QuotaControl

    approval = seeded.approval(seeded.release(submit=True))
    with seeded.engine.begin() as conn:
        conn.execute(update(QuotaControl).values(reconciliation_required=True))
    job = assert_status(seeded.prepare("appr2", approval), 200)["id"]
    assert_status(seeded.commit("appr2", job), 200)
