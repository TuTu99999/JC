import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import time

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session
from submission_support import signed_submission

from app.config import Settings
from app.main import create_app
from app.models.accounts import LoginSession, Membership, Project, Role, User
from app.models.approvals import Challenge, Decision
from app.models.cards import Card, CardKey, CardStatus, Profile
from app.models.inventory import ApkPolicy, Artifact, Device, Environment, Runner
from app.models.quota import QuotaControl
from app.models.releases import (
    Deployment,
    DeploymentStatus,
    ReleaseAction,
    ReleaseRequest,
    RequestStatus,
)
from app.security.card_signatures import canonical_bytes, card_event_hash
from app.security.tokens import token_hash
from app.services.accounts import passwords


@pytest.fixture
def approval_setup(database: tuple[Settings, Engine], tmp_path: Path):
    settings, engine = database
    settings.apk_storage_dir = tmp_path
    digest = sha256(b"test apk").hexdigest()
    (tmp_path / f"{digest}.apk").write_bytes(b"test apk")
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash("test")
        admin = User(username="admin", password_hash=hashed, is_admin=True)
        approver = User(username="approver", password_hash=hashed)
        developer = User(username="developer", password_hash=hashed)
        project = Project(name="test")
        deployers = [User(username=name, password_hash=hashed) for name in ("deployer", "other")]
        runner = Runner(name="runner", token_hash=token_hash("test-runner"), created_at=int(time()))
        wrong = Runner(name="wrong", token_hash=token_hash("wrong-runner"), created_at=int(time()))
        db.add_all([admin, approver, developer, project, runner, wrong, *deployers])
        db.flush()
        db.add_all(
            [
                Membership(project_id=project.id, user_id=approver.id, role=Role.APPROVER),
                Membership(project_id=project.id, user_id=developer.id, role=Role.DEVELOPER),
            ]
        )
        for deployer in deployers:
            db.add(Membership(project_id=project.id, user_id=deployer.id, role=Role.APPROVER))
        now = int(time())
        card = Card(
            owner_id=approver.id,
            status=CardStatus.ACTIVE,
            pin_changed_at=now,
            pin_expires_at=now + 36000,
            key_validity_days=365,
            pin_validity_days=180,
            quota_balance="1",
        )
        environment = Environment(project_id=project.id, name="stage")
        artifact = Artifact(
            project_id=project.id,
            uploaded_by=developer.id,
            created_at=now,
            size=1,
            package_name="com.example",
            version_code="1",
            version_name="1",
            permissions=[],
            sha256=digest,
            certificate_sha256="b" * 64,
        )
        db.add_all(
            [
                card,
                environment,
                artifact,
                ApkPolicy(
                    project_id=project.id,
                    package_name=artifact.package_name,
                    certificate_sha256=artifact.certificate_sha256,
                ),
            ]
        )
        db.flush()
        device = Device(environment_id=environment.id, name="test", serial="emulator-5554")
        device.runner_id = runner.id
        db.add(device)
        db.add(
            CardKey(
                card_id=card.id,
                key_version=1,
                public_key_hex=public.hex(),
                fingerprint=sha256(public).hexdigest(),
                valid_from=now,
                expires_at=now + 36000,
            )
        )
        db.flush()
        release = ReleaseRequest(
            requester_id=developer.id,
            approver_id=approver.id,
            project_id=project.id,
            environment_id=environment.id,
            device_id=device.id,
            artifact_id=artifact.id,
            revision=1,
            status=RequestStatus.PENDING_APPROVAL,
            action=ReleaseAction.RELEASE,
            reason="test",
            created_at=now,
            updated_at=now,
        )
        db.add(release)
    with TestClient(create_app(settings)) as client:
        yield client, engine, key, card.id, release.id


def auth(client: TestClient, username: str, key: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": "test"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}", "Idempotency-Key": key}


def completion_body(challenge, key, counter=1, message=None):
    digest = bytes.fromhex(challenge["descriptor_hash"])
    decision_signature = key.sign(
        (message or digest) + counter.to_bytes(8, "big"),
        ec.ECDSA(hashes.SHA256()),
    )
    return {"signature_hex": decision_signature.hex(), "sign_counter": str(counter)}


def signing_body(client, headers, request_id, card_id):
    path = f"/release-requests/{request_id}/comparison"
    response = client.get(path, headers=headers)
    assert response.status_code == 200, response.text
    return {
        "revision": 1,
        "card_id": card_id,
        "comparison_ack": True,
        "comparison_version": response.json()["comparison_version"],
    }


def test_challenge_is_session_bound_and_signature_checked(approval_setup):
    client, engine, key, card_id, request_id = approval_setup
    first = auth(client, "approver", "first-key")
    other = auth(client, "approver", "other-key")
    admin = auth(client, "admin", "admin-key")
    path = f"/release-requests/{request_id}/signing-challenges"
    params = signing_body(client, first, request_id, card_id)
    assert client.post(path, headers=admin, json=params).status_code == 403
    stale = client.post(path, headers=first, json={**params, "comparison_ack": False})
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "COMPARISON_STALE"
    created = client.post(path, headers=first, json=params)
    assert created.status_code == 200, created.text
    challenge = created.json()
    detail = f"/signing-challenges/{challenge['id']}"
    assert client.get(detail, headers=other).status_code == 403
    digest = bytes.fromhex(challenge["descriptor_hash"])
    assert sha256(canonical_bytes(challenge["descriptor"])).digest() == digest

    def proof(message: bytes, counter: int) -> dict:
        return completion_body(challenge, key, counter, message)

    complete = f"{detail}/complete"
    correct = proof(digest, 1)
    response = client.post(complete, headers=other, json=correct)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CHALLENGE_SESSION_MISMATCH"
    assert client.post(complete, headers=first, json=proof(digest, 0)).status_code == 409
    tampered = bytes([digest[0] ^ 1]) + digest[1:]
    assert client.post(complete, headers=first, json=proof(tampered, 1)).status_code == 409
    expired = client.post(path, headers={**first, "Idempotency-Key": "expired-key"}, json=params)
    assert expired.status_code == 200
    expired_id = expired.json()["id"]
    with engine.begin() as conn:
        conn.execute(update(Challenge).where(Challenge.id == expired_id).values(expires_at=0))
    assert (
        client.post(
            f"/signing-challenges/{expired_id}/complete",
            headers=first,
            json=correct,
        ).status_code
        == 409
    )
    approved = client.post(complete, headers=first, json=correct)
    assert approved.status_code == 200, approved.text
    approval = approved.json()
    assert approval["effective"] is True
    verification_path = f"/release-requests/{request_id}/verification"
    assert client.get(verification_path, headers=first).json()["can_deploy"] is True
    demo = client.post(f"{verification_path}-tests", headers=first, content=b"tampered")
    assert demo.status_code == 403
    client.app.state.settings.app_env = "lab"
    demo = client.post(
        f"{verification_path}-tests",
        content=b"tampered",
        headers={**first, "Content-Type": "application/octet-stream"},
    )
    assert demo.status_code == 200, demo.text
    assert demo.json()["signature_valid"]["ok"] is True
    assert demo.json()["artifact_hash_valid"]["ok"] is False
    assert demo.json()["can_deploy"] is False
    assert client.get(verification_path, headers=first).json()["can_deploy"] is True
    assert client.post(complete, headers=first, json=correct).json() == approval
    second_key = {**first, "Idempotency-Key": "another-key"}
    assert client.post(complete, headers=second_key, json=correct).status_code == 409
    assert client.get("/me/quota", headers=first).status_code == 404
    revocation = client.post(
        f"/approvals/{approval['id']}/revocation-challenges",
        headers=first,
        json={"card_id": card_id, "reason": "Revoke at zero balance"},
    )
    assert revocation.status_code == 200, revocation.text
    revocation_challenge = revocation.json()
    revocation_digest = bytes.fromhex(revocation_challenge["descriptor_hash"])
    revoked = client.post(
        f"/signing-challenges/{revocation_challenge['id']}/complete",
        headers=second_key,
        json={
            "sign_counter": "2",
            "signature_hex": key.sign(
                revocation_digest + (2).to_bytes(8, "big"),
                ec.ECDSA(hashes.SHA256()),
            ).hex(),
        },
    )
    assert revoked.status_code == 200, revoked.text
    assert client.get(f"/approvals/{approval['id']}", headers=first).json()["status"] == "REVOKED"
    assert client.get("/me/quota", headers=first).status_code == 404


@pytest.mark.parametrize("failure", ["revoked", "pin_expired", "key_expired"])
def test_card_state_blocks_challenge(approval_setup, failure: str):
    client, engine, _, card_id, request_id = approval_setup
    with engine.begin() as conn:
        if failure == "revoked":
            conn.execute(update(Card).where(Card.id == card_id).values(status=CardStatus.REVOKED))
        elif failure == "pin_expired":
            conn.execute(update(Card).where(Card.id == card_id).values(pin_expires_at=0))
        else:
            conn.execute(update(CardKey).where(CardKey.card_id == card_id).values(expires_at=0))
    headers = auth(client, "approver", "sign-key")
    response = client.post(
        f"/release-requests/{request_id}/signing-challenges",
        headers=headers,
        json=signing_body(client, headers, request_id, card_id),
    )
    assert response.status_code == 409


def test_runner_commit_consumes_approval_once_and_checks_ownership(approval_setup):
    client, engine, key, card_id, request_id = approval_setup
    signer = auth(client, "approver", "sign-request-key")
    base = auth(client, "deployer", "prepare-first")
    different = auth(client, "other", "other-deployer")
    admin = auth(client, "admin", "admin-runner")
    approvals = f"/release-requests/{request_id}/signing-challenges"
    challenge = client.post(
        approvals, headers=signer, json=signing_body(client, signer, request_id, card_id)
    )
    assert challenge.status_code == 200, challenge.text
    evidence = challenge.json()
    approval = client.post(
        f"/signing-challenges/{evidence['id']}/complete",
        headers=signer,
        json=completion_body(evidence, key),
    )
    assert approval.status_code == 200
    runners = client.get("/runners", headers=admin).json()
    runner_id = next(row["id"] for row in runners if row["name"] == "runner")
    body = {"approval_id": approval.json()["id"], "runner_id": runner_id}
    first = client.post("/deployments/prepare", headers=base, json=body)
    second = client.post(
        "/deployments/prepare",
        headers={**base, "Idempotency-Key": "prepare-second"},
        json=body,
    )
    assert first.status_code == second.status_code == 200
    paths = [f"/runner/jobs/{row.json()['id']}" for row in (first, second)]
    runner = {"X-Runner-Token": "test-runner"}
    denied = client.post(f"{paths[0]}/commit", headers={**runner, **different})
    assert denied.status_code == 403
    wrong = client.post(f"{paths[0]}/commit", headers={**base, "X-Runner-Token": "wrong-runner"})
    assert wrong.status_code == 403

    def commit(index: int):
        headers = {**base, **runner, "Idempotency-Key": f"commit-job-{index}"}
        return client.post(f"{paths[index]}/commit", headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(commit, (0, 1)))
    assert sorted(row.status_code for row in responses) == [200, 409]
    winner = next(i for i, row in enumerate(responses) if row.status_code == 200)
    denied = client.post(
        "/deployments/prepare",
        headers={**base, "Idempotency-Key": "prepare-after"},
        json=body,
    )
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "APPROVAL_CONSUMED"
    assert commit(winner).json() == responses[winner].json()
    job_id = responses[winner].json()["id"]
    unknown = client.post(
        f"/deployments/{job_id}/mark-unknown", headers=admin, json={"reason": "No connection"}
    )
    assert unknown.json()["status"] == "UNKNOWN"
    report = {
        "result": "SUCCEEDED",
        "installed_sha256": sha256(b"test apk").hexdigest(),
        "observed_version_code": "1",
        "message": "ok",
    }
    final = client.post(
        f"{paths[winner]}/report",
        headers={**runner, "Idempotency-Key": "report-first"},
        json=report,
    )
    assert final.status_code == 200, final.text
    assert final.json()["status"] == "SUCCEEDED"
    replay = client.post(
        f"{paths[winner]}/report",
        headers={**runner, "Idempotency-Key": "report-first"},
        json=report,
    )
    assert replay.json() == final.json()
    assert (
        client.post(
            f"{paths[winner]}/report",
            headers={**runner, "Idempotency-Key": "report-second"},
            json=report,
        ).status_code
        == 409
    )
    with Session(engine) as db:
        project_id = db.get_one(ReleaseRequest, request_id).project_id
    csv = client.get(f"/projects/{project_id}/history.csv", headers=base)
    assert csv.status_code == 200 and report["installed_sha256"] in csv.text


def test_runner_disable_keeps_unknown_jobs_reconcilable(approval_setup):
    client, engine, _, _, request_id = approval_setup
    admin = auth(client, "admin", "disable-runner")
    with Session(engine, expire_on_commit=False) as db, db.begin():
        release = db.get_one(ReleaseRequest, request_id)
        device = db.get_one(Device, release.device_id)
        deployer = db.scalars(select(User).where(User.username == "deployer")).one()
        now = int(time())
        jobs = [
            Deployment(
                request_id=release.id,
                device_id=device.id,
                runner_id=device.runner_id,
                prepared_by=deployer.id,
                status=status,
                prepared_at=now,
                started_at=now if status == DeploymentStatus.UNKNOWN else None,
            )
            for status in (DeploymentStatus.UNKNOWN, DeploymentStatus.PREPARED)
        ]
        db.add_all(jobs)
    unknown, prepared = jobs
    runners = client.get("/runners", headers=admin).json()
    runner = next(row for row in runners if row["id"] == device.runner_id)
    other = next(row for row in runners if row["name"] == "wrong")
    disable = f"/runners/{runner['id']}/disable"
    blocked = client.post(disable, headers=admin, json={"expected_version": runner["version"]})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "DEVICE_BUSY"
    assert blocked.json()["error"]["details"]["deployment_ids"] == [unknown.id]
    report = client.post(
        f"/runner/jobs/{unknown.id}/report",
        headers={"X-Runner-Token": "test-runner", "Idempotency-Key": "report-unknown"},
        json={
            "result": "FAILED",
            "installed_sha256": None,
            "observed_version_code": None,
            "message": "Install failed",
        },
    )
    assert report.status_code == 200, report.text
    disabled = client.post(
        disable,
        headers={**admin, "Idempotency-Key": "disable-after-report"},
        json={"expected_version": runner["version"]},
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["active"] is False
    with Session(engine) as db:
        assert db.get_one(Deployment, prepared.id).status == DeploymentStatus.CANCELLED
    rebound = client.post(
        f"/devices/{device.id}/runner", headers=admin, json={"runner_id": other["id"]}
    )
    assert rebound.status_code == 200, rebound.text


def test_two_distinct_approvals_and_freeze_commit_race(approval_setup):
    client, engine, first_key, first_card_id, request_id = approval_setup
    second_key = ec.generate_private_key(ec.SECP256R1())
    public = second_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    with Session(engine, expire_on_commit=False) as db, db.begin():
        original = db.get_one(ReleaseRequest, request_id)
        second_user = User(username="approver2", password_hash=passwords.hash("test"))
        db.add(second_user)
        db.flush()
        db.add(
            Membership(
                project_id=original.project_id,
                user_id=second_user.id,
                role=Role.APPROVER,
            )
        )
        now = int(time())
        second_card = Card(
            owner_id=second_user.id,
            status=CardStatus.ACTIVE,
            pin_changed_at=now,
            pin_expires_at=now + 36000,
            key_validity_days=365,
            pin_validity_days=180,
            quota_balance="1",
        )
        db.add(second_card)
        db.flush()
        db.add(
            CardKey(
                card_id=second_card.id,
                key_version=1,
                public_key_hex=public.hex(),
                fingerprint=sha256(public).hexdigest(),
                valid_from=now,
                expires_at=now + 36000,
            )
        )
        device = db.get_one(Device, original.device_id)
        runner_id = device.runner_id
    project_path = f"/projects/{original.project_id}"
    admin = auth(client, "admin", "policy-key")
    developer = auth(client, "developer", "draft-dual-key")
    deployer = auth(client, "deployer", "prepare-dual-key")
    policy = client.put(
        f"{project_path}/approval-policy",
        headers=admin,
        json={
            "expected_version": 1,
            "environments": [
                {"environment_id": original.environment_id, "required_approvals": 2},
            ],
        },
    )
    assert policy.status_code == 200, policy.text
    fields = {
        "project_id": original.project_id,
        "environment_id": original.environment_id,
        "device_id": original.device_id,
        "artifact_id": original.artifact_id,
        "reason": "Dual",
    }
    bypass = client.post(
        "/release-requests",
        headers=developer,
        json={
            **fields,
            "approver_id": original.approver_id,
        },
    )
    assert bypass.status_code == 409 and bypass.json()["error"]["code"] == "QUORUM_NOT_MET"
    duplicate = client.post(
        "/v2/release-requests",
        headers=developer,
        json={
            **fields,
            "approver_ids": [original.approver_id, original.approver_id],
        },
    )
    assert duplicate.status_code == 409
    created = client.post(
        "/v2/release-requests",
        headers=developer,
        json={
            **fields,
            "approver_ids": [original.approver_id, second_user.id],
        },
    )
    assert created.status_code == 200, created.text
    path = f"/release-requests/{created.json()['id']}"
    submission_proof = signed_submission(client, engine, developer, created.json()["id"])
    submitted = client.post(f"{path}/submit", headers=developer, json=submission_proof)
    assert submitted.status_code == 200, submitted.text
    group_id = submitted.json()["approval_group_id"]
    prepare = {"approval_group_id": group_id, "runner_id": runner_id}
    before = client.post("/v2/deployments/prepare", headers=deployer, json=prepare)
    assert before.status_code == 409 and before.json()["error"]["code"] == "QUORUM_NOT_MET"

    for count, username, card_id, key in (
        (1, "approver", first_card_id, first_key),
        (2, "approver2", second_card.id, second_key),
    ):
        signer = auth(client, username, f"challenge-{count}")
        challenge = client.post(
            f"/v2{path}/signing-challenges",
            headers=signer,
            json=signing_body(client, signer, created.json()["id"], card_id),
        )
        assert challenge.status_code == 200, challenge.text
        signed = challenge.json()
        assert signed["descriptor"]["approval_group_id"] == group_id
        approved = client.post(
            f"/signing-challenges/{signed['id']}/complete",
            headers=signer,
            json=completion_body(signed, key),
        )
        assert approved.status_code == 200, approved.text
        group = client.get(f"{path}/approval-group", headers=developer).json()
        assert group["signed_count"] == count
        assert group["effective"] is (count == 2)
        legacy = client.post(
            "/deployments/prepare",
            headers=deployer,
            json={
                "approval_id": approved.json()["id"],
                "runner_id": runner_id,
            },
        )
        assert legacy.status_code == 409
        assert legacy.json()["error"]["code"] == "APPROVAL_GROUP_INVALID"
    prepared = client.post("/v2/deployments/prepare", headers=deployer, json=prepare)
    assert prepared.status_code == 200, prepared.text
    job_id = prepared.json()["id"]
    runner = {"X-Runner-Token": "test-runner"}
    job_path = f"/runner/jobs/{job_id}"
    bundle = client.get(f"{job_path}/bundle", headers=runner)
    assert len(bundle.json()["approvals"]) == 2

    with ThreadPoolExecutor(max_workers=2) as pool:
        commit = pool.submit(
            client.post,
            f"{job_path}/commit",
            headers={**runner, **deployer},
        )
        freeze = pool.submit(
            client.post,
            f"{project_path}/freeze",
            headers=admin,
            json={"expected_version": 1, "reason": "Freeze race"},
        )
        committed, frozen = commit.result(), freeze.result()
    assert frozen.status_code == 200, frozen.text
    frozen_version = frozen.json()["version"]
    blocked_submit = client.post(f"{path}/resubmit", headers=developer, json=submission_proof)
    assert blocked_submit.status_code == 409
    assert blocked_submit.json()["error"]["code"] == "PROJECT_FROZEN"
    blocked_prepare = client.post(
        "/v2/deployments/prepare",
        headers={**deployer, "Idempotency-Key": "freeze-prepare"},
        json=prepare,
    )
    assert blocked_prepare.json()["error"]["code"] == "PROJECT_FROZEN"
    deployment = client.get(f"/deployments/{job_id}", headers=deployer).json()
    if committed.status_code == 200:
        assert deployment["status"] == "STARTED"
        report = client.post(
            f"{job_path}/report",
            headers={
                **runner,
                "Idempotency-Key": "report-during-freeze",
            },
            json={
                "result": "FAILED",
                "installed_sha256": None,
                "observed_version_code": None,
                "message": "Runner failed",
            },
        )
        assert report.status_code == 200
        after = "FAILED"
    else:
        assert committed.status_code == 409, committed.text
        assert committed.json()["error"]["code"] == "PROJECT_FROZEN"
        assert deployment["status"] == "CANCELLED"
        after = "CANCELLED"
    unfrozen = client.post(
        f"{project_path}/unfreeze",
        headers=admin,
        json={
            "expected_version": frozen_version,
            "reason": "Resume",
        },
    )
    assert unfrozen.status_code == 200
    assert client.get(f"/deployments/{job_id}", headers=deployer).json()["status"] == after


def test_comparison_uses_installed_baseline_for_release_and_rollback(approval_setup):
    client, engine, card_key, card_id, request_id = approval_setup
    fixture_data = json.loads((Path(__file__).parent / "fixtures/apk/fixtures.json").read_text())
    first, second = fixture_data[:2]
    developer = auth(client, "developer", "comparison-key")
    path = f"/release-requests/{request_id}/comparison"
    initial = client.get(path, headers=developer).json()
    assert initial["baseline"] is None and initial["base_deployment_id"] is None
    with Session(engine, expire_on_commit=False) as db, db.begin():
        row = db.get_one(ReleaseRequest, request_id)
        prior = []
        now = int(time())
        device = db.get_one(Device, row.device_id)
        policy = db.get_one(ApkPolicy, row.project_id)
        policy.package_name = first["package_name"]
        policy.certificate_sha256 = first["certificate_sha256"]
        for fixture in (first, second):
            fixture_file = Path(__file__).parent / "fixtures/apk" / fixture["file"]
            storage = client.app.state.settings.apk_storage_dir
            (storage / f"{fixture['sha256']}.apk").write_bytes(fixture_file.read_bytes())
            artifact = Artifact(
                project_id=row.project_id,
                uploaded_by=row.requester_id,
                created_at=now,
                **{
                    field: fixture[field]
                    for field in (
                        "package_name",
                        "version_code",
                        "version_name",
                        "certificate_sha256",
                        "permissions",
                        "sha256",
                        "size",
                    )
                },
            )
            db.add(artifact)
            db.flush()
            deployed = ReleaseRequest(
                project_id=row.project_id,
                environment_id=row.environment_id,
                device_id=row.device_id,
                artifact_id=artifact.id,
                approver_id=row.approver_id,
                requester_id=row.requester_id,
                action=ReleaseAction.RELEASE,
                status=RequestStatus.APPROVED,
                revision=1,
                reason="Installed",
                created_at=now,
                updated_at=now,
            )
            db.add(deployed)
            db.flush()
            job = Deployment(
                request_id=deployed.id,
                device_id=row.device_id,
                runner_id=device.runner_id,
                prepared_by=row.requester_id,
                status=DeploymentStatus.SUCCEEDED,
                prepared_at=now,
                finished_at=now,
                installed_sha256=artifact.sha256,
            )
            db.add(job)
            db.flush()
            prior.append(job.id)
            if fixture == second:
                row.artifact_id = artifact.id
        device.current_deployment_id = prior[0]
    compared = client.get(path, headers=developer).json()
    assert compared["base_deployment_id"] == prior[0]
    assert set(compared["permissions_added"]) == set(second["permissions"]) - set(
        first["permissions"]
    )
    assert set(compared["permissions_removed"]) == set(first["permissions"]) - set(
        second["permissions"]
    )
    with Session(engine) as db, db.begin():
        db.get_one(Device, row.device_id).current_deployment_id = prior[1]
    rollback = client.post(
        "/rollback-requests",
        headers=developer,
        json={
            "target_deployment_id": prior[0],
            "approver_id": row.approver_id,
            "reason": "Rollback",
        },
    )
    assert rollback.status_code == 200, rollback.text
    proof = client.get(f"/release-requests/{rollback.json()['id']}/comparison", headers=developer)
    assert proof.json()["baseline"]["sha256"] == second["sha256"]
    assert proof.json()["proposed"]["sha256"] == first["sha256"]
    rollback_id = rollback.json()["id"]
    release_path = f"/release-requests/{rollback_id}"
    submitted = client.post(f"{release_path}/submit", headers=developer,
                            json=signed_submission(client, engine, developer, rollback_id))
    assert submitted.status_code == 200
    signer = auth(client, "approver", "rollback-signature")
    challenge = client.post(
        f"{release_path}/signing-challenges",
        headers=signer,
        json=signing_body(client, signer, rollback_id, card_id),
    )
    assert challenge.status_code == 200, challenge.text
    signed = challenge.json()
    assert signed["descriptor"]["action"] == "ROLLBACK"
    assert signed["descriptor"]["base_deployment_id"] == prior[1]
    approval = client.post(
        f"/signing-challenges/{signed['id']}/complete",
        headers=signer,
        json=completion_body(signed, card_key),
    )
    assert approval.status_code == 200
    deployer = auth(client, "deployer", "rollback-prepare")
    prepare = client.post(
        "/deployments/prepare",
        headers=deployer,
        json={
            "approval_id": approval.json()["id"],
            "runner_id": device.runner_id,
        },
    )
    assert prepare.status_code == 200, prepare.text
    job_path = f"/runner/jobs/{prepare.json()['id']}"
    runner = {"X-Runner-Token": "test-runner", "Idempotency-Key": "rollback-runner"}
    committed = client.post(f"{job_path}/commit", headers={**deployer, **runner})
    assert committed.status_code == 200, committed.text
    report = client.post(
        f"{job_path}/report",
        headers=runner,
        json={
            "result": "SUCCEEDED",
            "installed_sha256": first["sha256"],
            "observed_version_code": first["version_code"],
            "message": "Rollback installed",
        },
    )
    assert report.status_code == 200
    deployments = client.get(f"/devices/{row.device_id}/deployments", headers=deployer)
    assert deployments.json()["current_deployment_id"] == report.json()["id"]


def test_removed_quota_endpoints_and_capabilities(approval_setup):
    client, _, _, card_id, _ = approval_setup
    for username in ("admin", "developer", "approver"):
        headers = auth(client, username, "removed-quota")
        me = client.get("/me", headers=headers).json()
        assert "admin.quota" not in me["system_capabilities"]
        for method, path in (
            ("GET", "/me/quota"),
            ("GET", "/me/quota-transactions"),
            ("POST", f"/cards/{card_id}/quota-grants"),
            ("POST", "/quota-grants/removed/claim"),
            ("POST", "/quota-reconciliation/confirm"),
        ):
            assert client.request(method, path, headers=headers, json={}).status_code == 404


@pytest.mark.parametrize("reuse_counter", [False, True], ids=["zero-balance", "same-counter"])
def test_zero_balance_signing_preserves_counter_replay_protection(approval_setup, reuse_counter):
    client, engine, key, card_id, request_id = approval_setup
    balance = 0
    with Session(engine, expire_on_commit=False) as db, db.begin():
        db.get_one(Card, card_id).quota_balance = str(balance)
        original = db.get_one(ReleaseRequest, request_id)
        second = ReleaseRequest(
            **{
                field: getattr(original, field)
                for field in (
                    "project_id",
                    "artifact_id",
                    "environment_id",
                    "device_id",
                    "requester_id",
                    "approver_id",
                    "reason",
                    "action",
                    "status",
                    "revision",
                    "created_at",
                    "updated_at",
                )
            }
        )
        db.add(second)
    headers = auth(client, "approver", "sign-quota")
    challenges = []
    for identifier in (request_id, second.id):
        idem = {**headers, "Idempotency-Key": f"new-challenge-{identifier}"}
        response = client.post(
            f"/release-requests/{identifier}/signing-challenges",
            headers=idem,
            json=signing_body(client, headers, identifier, card_id),
        )
        assert response.status_code == 200, response.text
        challenges.append(response.json())

    def complete(index):
        challenge = challenges[index]
        idem = {**headers, "Idempotency-Key": f"complete-quota-{index}"}
        return client.post(
            f"/signing-challenges/{challenge['id']}/complete",
            headers=idem,
            json=completion_body(challenge, key, counter=1 if reuse_counter else index + 1),
        )

    if reuse_counter:
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(complete, (0, 1)))
        assert sorted(response.status_code for response in responses) == [200, 409]
        rejected = next(r.json()["error"] for r in responses if r.status_code == 409)
        assert rejected["code"] == "INVALID_STATE"
        assert rejected["message"] == "Card signature counter must increase."
    else:
        for index in (0, 1):
            response = complete(index)
            assert response.status_code == 200, response.text
    with Session(engine) as db:
        assert db.get_one(Card, card_id).quota_balance == "0"
        assert db.get_one(Card, card_id).last_sign_counter == ("1" if reuse_counter else "2")


def test_photo_is_normalized_encrypted_and_private(approval_setup):
    client, engine, _, card_id, _ = approval_setup
    owner = auth(client, "approver", "sync-photo")
    outsider = auth(client, "developer", "other-photo")
    admin = auth(client, "admin", "admin-photo")
    png = BytesIO()
    metadata = PngInfo()
    metadata.add_text("description", "remove this metadata")
    Image.new("RGB", (32, 32), "red").save(png, format="PNG", pnginfo=metadata)
    headers = {**owner, "Content-Type": "image/png"}
    assert (
        client.put(
            "/me/profile/photo?expected_version=1",
            headers=headers,
            content=bytes(32769),
        ).status_code
        == 413
    )
    assert (
        client.put(
            "/me/profile/photo?expected_version=1",
            headers=headers,
            content=b"wrong",
        ).status_code
        == 422
    )
    synced = client.put(
        "/me/profile/photo?expected_version=1", headers=headers, content=png.getvalue()
    )
    assert synced.status_code == 200, synced.text
    photo = client.get("/me/profile/photo", headers=owner)
    assert photo.status_code == 200
    assert b"remove this metadata" not in photo.content
    assert sha256(photo.content).hexdigest() == synced.json()["photo_sha256"]
    resource = f"/cards/{card_id}/profile/photo"
    assert client.get(resource, headers=outsider).status_code == 403
    assert client.get(resource, headers=admin).content == photo.content
    with Session(engine) as db:
        user_id = db.get_one(Card, card_id).owner_id
        stored = db.get_one(Profile, user_id).photo
    assert stored is not None and stored != photo.content


def test_archive_opens_slot_33_without_changing_quota_or_counter(approval_setup):
    client, engine, key, card_id, request_id = approval_setup
    headers = auth(client, "approver", "archive-33-test")
    with Session(engine, expire_on_commit=False) as db, db.begin():
        card = db.get_one(Card, card_id)
        owner_session = db.scalar(select(LoginSession).where(LoginSession.user_id == card.owner_id))
        card.last_sign_counter = "32"
        rows = []
        for counter in range(1, 33):
            digest = sha256(str(counter).encode()).hexdigest()
            rows.append(
                Challenge(
                    request_id=request_id,
                    revision=1,
                    action=Decision.RELEASE,
                    card_id=card_id,
                    key_version=1,
                    session_id=owner_session.id,
                    nonce="0" * 64,
                    descriptor={},
                    descriptor_hash=digest,
                    expires_at=int(time()) - 1,
                    completed_at=int(time()) - 2,
                    accepted_counter=str(counter),
                )
            )
        db.add_all(rows)
    payload = signing_body(client, headers, request_id, card_id)
    sign_path = f"/release-requests/{request_id}/signing-challenges"
    blocked = client.post(sign_path, headers=headers, json=payload)
    assert blocked.status_code == 409 and "Archive" in blocked.json()["error"]["message"]
    records = []
    for row in rows:
        counter = int(row.accepted_counter)
        signature = key.sign(
            bytes.fromhex(row.descriptor_hash) + counter.to_bytes(8, "big"),
            ec.ECDSA(hashes.SHA256()),
        )
        records.append(
            {
                "descriptor_hash": row.descriptor_hash,
                "key_version": 1,
                "sign_counter": str(counter),
                "signature_hex": signature.hex(),
            }
        )
    result = client.post(
        f"/cards/{card_id}/receipt-archives",
        headers=headers,
        json={
            "receipts": records,
        },
    )
    assert result.status_code == 200, result.text
    assert len(result.json()) == 32
    assert client.get("/me/quota", headers=headers).status_code == 404
    assert client.get(f"/cards/{card_id}", headers=headers).json()["last_sign_counter"] == "32"
    challenge = client.post(sign_path, headers=headers, json=payload)
    assert challenge.status_code == 200
    proof = completion_body(challenge.json(), key, counter=33)
    complete = client.post(
        f"/signing-challenges/{challenge.json()['id']}/complete",
        headers=headers,
        json=proof,
    )
    assert complete.status_code == 200


def test_obsolete_quota_restore_flag_does_not_block_signing(approval_setup):
    client, engine, _, card_id, request_id = approval_setup
    owner = auth(client, "approver", "restored-signing-test")
    with engine.begin() as conn:
        conn.execute(update(QuotaControl).values(reconciliation_required=True, version=2))
    response = client.post(
        f"/release-requests/{request_id}/signing-challenges",
        headers=owner,
        json=signing_body(client, owner, request_id, card_id),
    )
    assert response.status_code == 200, response.text


def key_pin_proof(private_key, card_id, counter):
    digest = card_event_hash("releasepass.card.pin-event.v1", card_id, 1)
    signature = private_key.sign(digest + counter.to_bytes(8, "big"), ec.ECDSA(hashes.SHA256()))
    return {"key_version": 1, "sign_counter": str(counter), "signature_hex": signature.hex()}


def test_expired_signature_cannot_become_approval_via_retired_quota_api(approval_setup):
    client, engine, key, card_id, request_id = approval_setup
    owner = auth(client, "approver", "session-to-expire")
    path = f"/release-requests/{request_id}"
    created = client.post(
        f"{path}/signing-challenges",
        headers=owner,
        json=signing_body(client, owner, request_id, card_id),
    )
    assert created.status_code == 200
    challenge = created.json()
    with engine.begin() as conn:
        conn.execute(update(Challenge).where(Challenge.id == challenge["id"]).values(expires_at=0))
    signing_path = f"/signing-challenges/{challenge['id']}"
    body = completion_body(challenge, key)
    assert client.post(f"{signing_path}/complete", headers=owner, json=body).status_code == 409
    assert (
        client.post(f"{signing_path}/quota-reconcile", headers=owner, json=body).status_code == 404
    )
    assert client.get(f"{path}/approvals", headers=owner).json() == []
    assert client.get(f"{path}/verification", headers=owner).json()["can_deploy"] is False
