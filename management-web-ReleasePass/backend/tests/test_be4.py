from base64 import b64encode
from collections.abc import Iterator
from hashlib import sha256
from io import BytesIO
from time import time
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.models.approvals import Approval, ApprovalStatus
from app.models.cards import Card, CardKey, Profile, ProfileChange
from app.models.inventory import Artifact, Device, Environment, Runner
from app.models.releases import Deployment, DeploymentStatus, ReleaseAction, ReleaseRequest
from app.models.releases import RequestStatus as State
from app.security.card_signatures import canonical_bytes, signed_counter_message
from app.services.accounts import passwords

FIELDS = {
    "display_name": "Nguyễn Ánh",
    "email": "anh@example.test",
    "department": None,
    "job_title": "Approver",
}


@pytest.fixture
def registry(database: tuple[Settings, Engine]) -> Iterator:
    settings, engine = database
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash("test-be4-password")
        users = {
            name: User(username=name, password_hash=hashed, is_admin=name.startswith("admin"))
            for name in ("admin", "admin2", "dev1", "appr1", "appr2")
        }
        p1 = Project(name="P1-Demo")
        p2 = Project(name="P2-Other")
        db.add_all([*users.values(), p1, p2])
        db.flush()
        db.add_all(
            [
                Membership(project_id=p1.id, user_id=users["dev1"].id, role=Role.DEVELOPER),
                Membership(project_id=p1.id, user_id=users["appr1"].id, role=Role.APPROVER),
                Membership(project_id=p2.id, user_id=users["appr2"].id, role=Role.APPROVER),
                Profile(
                    user_id=users["appr1"].id, display_name="Initial Owner", employee_code="E42"
                ),
            ]
        )
    with TestClient(create_app(settings)) as client:
        auth = {}
        for name in users:
            result = client.post(
                "/auth/login", json={"username": name, "password": "test-be4-password"}
            )
            assert result.status_code == 200, result.text
            auth[name] = {"Authorization": f"Bearer {result.json()['token']}"}
        yield client, engine, auth, users, (p1.id, p2.id)


def keyed(auth: dict[str, str]) -> dict[str, str]:
    return {**auth, "Idempotency-Key": str(uuid4())}


def enroll(client: TestClient, admin: dict[str, str], owner_id: str):
    response = client.post(
        "/cards/enrollments",
        headers=admin,
        json={"user_id": owner_id, "key_validity_days": 365, "pin_validity_days": 180},
    )
    assert response.status_code == 200, response.text
    enrollment = response.json()
    key = ec.generate_private_key(ec.SECP256R1())
    response = client.post(
        f"/cards/enrollments/{enrollment['id']}/complete",
        headers=admin,
        json={
            "public_key_hex": key.public_key()
            .public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
            .hex(),
            "proof_signature_hex": key.sign(
                bytes.fromhex(enrollment["nonce"]),
                ec.ECDSA(hashes.SHA256()),
            ).hex(),
        },
    )
    assert response.status_code == 200, response.text
    return enrollment["card_id"], key


def proof(change: dict, key: ec.EllipticCurvePrivateKey, counter: str) -> dict:
    descriptor = change["descriptor"]
    assert descriptor["domain"] == "releasepass.profile_change.v1"
    digest = sha256(canonical_bytes(descriptor)).digest()
    assert digest.hex() == change["descriptor_hash"]
    return {
        "key_version": descriptor["key_version"],
        "sign_counter": counter,
        "signature_hex": key.sign(
            signed_counter_message(digest, counter), ec.ECDSA(hashes.SHA256())
        ).hex(),
    }


def photo(width: int = 2) -> dict[str, str]:
    buffer = BytesIO()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", "remove this metadata")
    Image.new("RGB", (width, 2), "red").save(buffer, format="PNG", pnginfo=metadata)
    return {"content_type": "image/png", "data_base64": b64encode(buffer.getvalue()).decode()}


def test_registry_and_profile_consent(registry) -> None:
    client, engine, auth, users, _ = registry
    card_id, key = enroll(client, auth["admin"], users["appr1"].id)
    _, other_key = enroll(client, auth["admin"], users["appr2"].id)
    card_url = f"/cards/{card_id}"
    assert client.get("/cards").status_code == 401
    assert client.get("/cards", headers=auth["appr1"]).status_code == 403
    assert client.get(card_url, headers=auth["appr1"]).status_code == 200
    for query in ("INITIAL ow", "APPR1"):
        listed = client.get(
            "/cards", headers=auth["admin"], params={"owner_query": query, "status": "ACTIVE"}
        ).json()
        assert [card["id"] for card in listed] == [card_id]
        assert listed[0]["owner_username"] == "appr1"
        assert listed[0]["owner_display_name"] == "Initial Owner"
    assert client.get("/cards", headers=auth["admin"], params={"status": "REVOKED"}).json() == []

    url = f"{card_url}/profile-changes"
    admin = keyed(auth["admin"])
    assert (
        client.post(url, headers=keyed(auth["appr2"]), json={"fields": FIELDS}).status_code == 403
    )
    assert client.post(url, headers=auth["admin"], json={"fields": FIELDS}).status_code == 400
    for body in (
        {"employee_code": "replace", "fields": FIELDS},
        {"fields": {**FIELDS, "employee_code": "replace"}},
    ):
        assert client.post(url, headers=admin, json=body).status_code == 422
    assert client.post(url, headers=admin, json={"photo": photo(257)}).status_code == 413
    oversized = {"content_type": "image/png", "data_base64": b64encode(b"0" * 32769).decode()}
    assert client.post(url, headers=admin, json={"photo": oversized}).status_code == 413

    body = {"fields": FIELDS, "photo": photo()}
    start = int(time())
    response = client.post(url, headers=admin, json=body)
    assert response.status_code == 200, response.text
    change = response.json()
    assert start + 600 <= change["expires_at"] <= int(time()) + 600
    assert change["status"] == "PENDING"
    assert change["descriptor"]["owner_user_id"] == users["appr1"].id
    assert (
        change["content_hash"]
        == sha256(canonical_bytes({"fields": FIELDS, "photo": change["photo"]})).hexdigest()
    )
    assert client.post(url, headers=admin, json=body).json() == change
    assert (
        client.get("/me/profile", headers=auth["appr1"]).json()["display_name"] == "Initial Owner"
    )
    path = f"/profile-changes/{change['id']}"
    for name in ("admin", "appr1"):
        assert client.get(path, headers=auth[name]).json() == change
    for name in ("admin2", "appr2", "dev1"):
        assert client.get(path, headers=auth[name]).status_code == 403
    assert client.get(path).status_code == 401
    complete = f"{path}/complete"
    signed = proof(change, key, "1")
    assert client.post(complete, headers=auth["appr1"], json=signed).status_code == 400
    for name in ("admin", "appr2", "dev1"):
        assert client.post(complete, headers=keyed(auth[name]), json=signed).status_code == 403
    rejected = client.post(
        complete, headers=keyed(auth["appr1"]), json=proof(change, other_key, "1")
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "PROFILE_CHANGE_INVALID"
    assert client.get(card_url, headers=auth["appr1"]).json()["last_sign_counter"] == "0"

    owner = keyed(auth["appr1"])
    response = client.post(complete, headers=owner, json=signed)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "COMPLETED"
    assert client.post(complete, headers=owner, json=signed).json() == response.json()
    rejected = client.post(complete, headers=keyed(auth["appr1"]), json=signed)
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "PROFILE_CHANGE_INVALID"
    assert client.get(path, headers=auth["admin"]).json() == response.json()
    profile = client.get("/me/profile", headers=owner).json()
    assert profile["employee_code"] == "E42"
    assert {name: profile[name] for name in FIELDS} == FIELDS
    downloaded = client.get("/me/profile/photo", headers=owner)
    assert downloaded.status_code == 200
    assert (
        profile["photo_sha256"]
        == change["photo"]["sha256"]
        == sha256(downloaded.content).hexdigest()
    )
    assert b"remove this metadata" not in downloaded.content
    assert client.get(card_url, headers=owner).json()["last_sign_counter"] == "1"
    with Session(engine) as db:
        row = db.get_one(ProfileChange, change["id"])
        assert row.completed_session_id is not None
        assert row.photo is not None and row.photo != downloaded.content


@pytest.mark.parametrize("owner_name", ["appr1", "dev1"])
def test_owner_stages_profile_and_only_applies_after_card_proof(registry, owner_name) -> None:
    client, _, auth, users, _ = registry
    card_id, key = enroll(client, auth["admin"], users[owner_name].id)
    url = f"/cards/{card_id}/profile-changes"
    body = {"fields": FIELDS, "photo": photo()}
    owner = keyed(auth[owner_name])
    before = client.get("/me/profile", headers=owner).json()
    response = client.post(url, headers=owner, json=body)
    assert response.status_code == 200, response.text
    change = response.json()
    assert change["created_by"] == users[owner_name].id
    assert change["status"] == "PENDING"
    assert client.post(url, headers=owner, json=body).json() == change
    assert client.get("/me/profile", headers=owner).json() == before
    assert client.get(url, headers=owner).json() == [change]
    assert client.get(url, headers=auth["appr2"]).status_code == 403
    assert client.post(url, headers=keyed(auth["appr2"]), json=body).status_code == 403
    complete = f"/profile-changes/{change['id']}/complete"
    signed = proof(change, key, "1")
    assert client.post(complete, headers=keyed(auth["admin"]), json=signed).status_code == 403
    result = client.post(complete, headers=keyed(auth[owner_name]), json=signed)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "COMPLETED"
    profile = client.get("/me/profile", headers=owner).json()
    assert {name: profile[name] for name in FIELDS} == FIELDS
    assert profile["employee_code"] == before["employee_code"]
    assert client.get(url, headers=owner).json() == []


def test_expired_stale_and_reused_counter_profile_consent(registry) -> None:
    client, engine, auth, users, _ = registry
    card_id, key = enroll(client, auth["admin"], users["appr1"].id)

    def start() -> dict:
        response = client.post(
            f"/cards/{card_id}/profile-changes",
            headers=keyed(auth["admin"]),
            json={"photo": photo()},
        )
        assert response.status_code == 200, response.text
        return response.json()

    def finish(change: dict, counter: str):
        return client.post(
            f"/profile-changes/{change['id']}/complete",
            headers=keyed(auth["appr1"]),
            json=proof(change, key, counter),
        )

    expired = start()
    with engine.begin() as db:
        db.execute(
            update(ProfileChange).where(ProfileChange.id == expired["id"]).values(expires_at=1)
        )
    assert (
        client.get(f"/profile-changes/{expired['id']}", headers=auth["appr1"]).json()["status"]
        == "EXPIRED"
    )
    first, stale = start(), start()
    assert finish(first, "2").status_code == 200
    for change, counter in ((expired, "3"), (stale, "3"), (start(), "2")):
        denied = finish(change, counter)
        assert denied.status_code == 409
        assert denied.json()["error"]["code"] == "PROFILE_CHANGE_INVALID"
    assert client.get(f"/cards/{card_id}", headers=auth["appr1"]).json()["last_sign_counter"] == "2"


def test_retired_grant_lists_are_unavailable(registry) -> None:
    client, _, auth, _, _ = registry
    for headers in ({}, auth["admin"], auth["appr1"], auth["dev1"]):
        for path in ("/quota-grants", "/me/quota-grants"):
            assert client.get(path, headers=headers).status_code == 404


def test_work_summary_counts_and_project_scope(registry) -> None:
    client, engine, auth, users, projects = registry
    card_id, _ = enroll(client, auth["admin"], users["appr1"].id)
    dev_id = users["dev1"].id
    reviewer_id = users["appr1"].id
    other_id = users["appr2"].id
    now = int(time())
    with Session(engine) as db, db.begin():
        db.execute(update(Card).where(Card.id == card_id).values(pin_expires_at=now + 60))
        db.execute(update(CardKey).where(CardKey.card_id == card_id).values(expires_at=now - 1))
        runner = Runner(name="Test runner", token_hash=b"r" * 32, created_at=now)
        db.add(runner)
        for index, project_id in enumerate(projects):
            env = Environment(name="staging", project_id=project_id)
            artifact = Artifact(
                project_id=project_id,
                sha256=str(index) * 64,
                size=1,
                package_name="test.package",
                version_name="1",
                version_code="1",
                certificate_sha256="c" * 64,
                permissions=[],
                uploaded_by=dev_id,
                created_at=now,
            )
            db.add_all([env, artifact])
            db.flush()
            device = Device(environment_id=env.id, name="Device", serial="test-device")
            db.add(device)
            db.flush()

            def new_request(
                status: State,
                requester: str,
                assigned: str,
                *,
                group: bool = False,
                project_id: str = project_id,
                artifact_id: str = artifact.id,
                environment_id: str = env.id,
                device_id: str = device.id,
            ) -> ReleaseRequest:
                row = ReleaseRequest(
                    project_id=project_id,
                    artifact_id=artifact_id,
                    environment_id=environment_id,
                    device_id=device_id,
                    requester_id=requester,
                    approver_id=assigned if not group else None,
                    approver_ids=[assigned] if group else None,
                    reason="Work summary test",
                    action=ReleaseAction.RELEASE,
                    status=status,
                    revision=1,
                    created_at=now,
                    updated_at=now,
                )
                db.add(row)
                return row

            first = new_request(
                State.PENDING_APPROVAL, dev_id, reviewer_id if index == 0 else other_id
            )
            db.flush()
            for status in (
                [DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN]
                if index == 0
                else [DeploymentStatus.UNKNOWN] * 3
            ):
                db.add(
                    Deployment(
                        request_id=first.id,
                        device_id=device.id,
                        runner_id=runner.id,
                        prepared_by=reviewer_id,
                        status=status,
                        prepared_at=now,
                        started_at=now,
                    )
                )
            if index == 0:
                for _ in range(105):
                    new_request(State.DRAFT, dev_id, reviewer_id)
                new_request(State.DRAFT, other_id, reviewer_id)
                new_request(State.REJECTED, dev_id, reviewer_id)
                new_request(State.PARTIALLY_APPROVED, dev_id, reviewer_id, group=True)
                signed = new_request(State.PARTIALLY_APPROVED, dev_id, reviewer_id, group=True)
                db.flush()
                db.add(
                    Approval(
                        request_id=signed.id,
                        revision=1,
                        approver_id=reviewer_id,
                        card_id=card_id,
                        key_version=1,
                        descriptor={},
                        descriptor_hash="a" * 64,
                        sign_counter="1",
                        signature_hex="00",
                        status=ApprovalStatus.ISSUED,
                        issued_at=now,
                        expires_at=now + 300,
                    )
                )
    p1, p2 = (f"/projects/{project_id}/work-summary" for project_id in projects)
    assert client.get(p1).status_code == 401
    assert client.get(p2, headers=auth["dev1"]).status_code == 403
    assert client.get(p1, headers=auth["appr2"]).status_code == 403
    response = client.get(p1, headers=auth["dev1"])
    assert response.status_code == 200, response.text
    developer = response.json()
    assert developer["assigned_to_me_pending"] == 0
    assert developer["my_requests_by_status"] == {
        "DRAFT": 105,
        "PENDING_APPROVAL": 1,
        "PARTIALLY_APPROVED": 2,
        "REJECTED": 1,
        "APPROVED": 0,
        "WITHDRAWN": 0,
    }
    assert developer["deployments"] == {"started": 1, "unknown": 1}
    assert developer["card_warnings"] == {"key": 0, "pin": 0}
    approver = client.get(p1, headers=auth["appr1"]).json()
    assert approver["assigned_to_me_pending"] == 2
    assert sum(approver["my_requests_by_status"].values()) == 0
    assert approver["card_warnings"] == {"key": 1, "pin": 1}
    admin = client.get(p2, headers=auth["admin"]).json()
    assert admin["deployments"] == {"started": 0, "unknown": 3}
    assert admin["assigned_to_me_pending"] == 0
    assert admin["card_warnings"] == {"key": 0, "pin": 0}


def test_owner_can_only_change_contact_email(registry) -> None:
    client, _, auth, _, _ = registry
    owner = auth["appr1"]
    current = client.get("/me/profile", headers=owner).json()
    body = {
        "display_name": current["display_name"],
        "department": current["department"],
        "job_title": current["job_title"],
        "email": "owner@example.test",
        "expected_version": current["profile_version"],
    }
    for field, value in (
        ("display_name", "Self Renamed"),
        ("department", "Other unit"),
        ("job_title", "Director"),
    ):
        response = client.put("/me/profile", headers=keyed(owner), json={**body, field: value})
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "FORBIDDEN"
    response = client.put("/me/profile", headers=keyed(owner), json=body)
    assert response.status_code == 200, response.text
    updated = client.get("/me/profile", headers=owner).json()
    assert updated["email"] == "owner@example.test"
    assert updated["display_name"] == current["display_name"]
    assert updated["profile_version"] == current["profile_version"] + 1
