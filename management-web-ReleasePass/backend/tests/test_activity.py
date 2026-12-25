import csv
from io import StringIO
from time import time
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import Project, User
from app.models.approvals import Approval, ApprovalStatus, Revocation
from app.models.quota import QuotaTransaction, TransactionStatus, TransactionType
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest


@pytest.fixture
def history_setup(approval_setup):  # noqa: F811
    client, engine, _, card_id, request_id = approval_setup
    now = int(time())
    with Session(engine) as db, db.begin():
        release = db.get_one(ReleaseRequest, request_id)
        owner = release.approver_id
        project_id = release.project_id
        release.reason = "=formula-test"
        admin_id = db.scalar(select(User.id).where(User.username == "admin"))
        approval = Approval(
            request_id=request_id,
            revision=1,
            approver_id=owner,
            card_id=card_id,
            key_version=1,
            descriptor={},
            descriptor_hash="ab" * 32,
            sign_counter="1",
            signature_hex="3006020101020101",
            status=ApprovalStatus.REVOKED,
            issued_at=now - 10,
            expires_at=now + 3600,
        )
        db.add(approval)
        db.flush()
        db.add(
            Revocation(
                approval_id=approval.id,
                actor_id=owner,
                reason="test revoke",
                created_at=now - 9,
            )
        )
        # Deployment runner/device must be a valid registered pair from the fixture.
        from app.models.inventory import Device

        device = db.get_one(Device, release.device_id)
        db.add(
            Deployment(
                request_id=request_id,
                approval_id=approval.id,
                device_id=release.device_id,
                runner_id=device.runner_id,
                prepared_by=owner,
                status=DeploymentStatus.SUCCEEDED,
                prepared_at=now - 8,
                started_at=now - 7,
                finished_at=now - 6,
                observed_version_code="2",
                installed_sha256="ab" * 32,
            )
        )

        def tx(user_id, index, project=project_id):
            return QuotaTransaction(
                type=TransactionType.GRANT_RECEIVED,
                card_id=card_id,
                owner_id=user_id,
                granted_by=admin_id,
                project_id=project,
                delta="10",
                balance_before="9007199254740993",
                balance_after="9007199254741003",
                operation_id=str(uuid4()),
                key_version=1,
                sign_counter=str(index),
                created_at=now,
                status=TransactionStatus.RECONCILED,
                descriptor_hash="ab" * 32,
                signature_hex="3006020101020101",
            )

        db.add_all([tx(owner, i) for i in range(12)])
        db.add(tx(owner, 99, None))  # Personal grant is not tied to one project.
        db.add(tx(admin_id, 100))  # Must never leak another owner's quota.
        private = Project(name="Private")
        db.add(private)
        db.flush()
        private_id = private.id
        db.add(tx(owner, 101, private_id))
    return client, auth(client, "approver", "activity-test"), project_id, private_id, now


def test_activity_filters_paginates_all_sources_without_duplicate_or_private_rows(history_setup):
    client, headers, project_id, private_id, now = history_setup
    first = client.get("/me/activity", headers=headers)
    assert first.status_code == 200, first.text
    page = first.json()
    assert page["total"] == 5 and len(page["items"]) == 5
    second = client.get("/me/activity?offset=10", headers=headers).json()
    rows = page["items"] + second["items"]
    assert len({r["id"] for r in rows}) == 5
    assert {r["kind"] for r in rows} == {"SIGNING", "DEPLOYMENT"}
    assert all(r["project_id"] != private_id for r in rows)
    assert client.get("/me/activity", headers=headers).json() == page
    assert client.get("/me/activity?kind=QUOTA", headers=headers).status_code == 422
    assert all(row.get("transaction") is None for row in rows)
    scoped = client.get(f"/me/activity?project_id={project_id}", headers=headers).json()
    assert scoped["total"] == 5
    assert client.get(f"/me/activity?from_time={now + 1}", headers=headers).json()["total"] == 0
    assert client.get(f"/me/activity?to_time={now}", headers=headers).json()["total"] == 5
    assert client.get(f"/me/activity?project_id={private_id}", headers=headers).status_code == 403
    assert client.get("/me/activity?kind=INVALID", headers=headers).status_code == 422


def test_activity_export_matches_filters_and_escapes_formulas(history_setup):
    client, headers, project_id, _, _ = history_setup
    response = client.get(
        f"/me/activity.csv?kind=SIGNING&project_id={project_id}&limit=1&offset=100", headers=headers
    )
    assert response.status_code == 200, response.text
    rows = list(csv.DictReader(StringIO(response.text.lstrip("\ufeff"))))
    assert len(rows) == 2
    assert {r["kind"] for r in rows} == {"SIGNING"}
    assert all(r["request_reason"] == "'=formula-test" for r in rows)
    assert response.headers["cache-control"] == "no-store"


def test_activity_is_not_granted_implicitly_to_admin_or_developer(approval_setup):  # noqa: F811
    client, *_ = approval_setup
    for route in ("/me/activity", "/me/activity.csv"):
        assert client.get(route).status_code == 401
        for username in ("admin", "developer"):
            assert (
                client.get(route, headers=auth(client, username, "no-history")).status_code == 403
            )


def test_archived_deployments_leave_lists_but_preserve_baselines_and_spent_approvals(history_setup):
    from app.models.inventory import Device
    from app.services.comparison import comparison_for

    client, headers, project_id, _, now = history_setup
    factory = client.app.state.session_factory
    with factory() as db, db.begin():
        job = db.scalars(select(Deployment)).one()
        job_id, device_id, request_id = job.id, job.device_id, job.request_id
        db.get_one(Device, device_id).current_deployment_id = job_id
        approval = db.get_one(Approval, job.approval_id)
        approval.status = ApprovalStatus.CONSUMED
        db.flush()
        before = comparison_for(db, db.get_one(ReleaseRequest, request_id)).model_dump()
    response = client.get(f"/deployments?project_id={project_id}", headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1
    with factory() as db, db.begin():
        db.get_one(Deployment, job_id).archived_at = now
    assert client.get(f"/deployments?project_id={project_id}", headers=headers).json() == []
    device = client.get(f"/devices/{device_id}/deployments", headers=headers).json()
    assert device["jobs"] == [] and device["current_deployment_id"] == job_id
    history = client.get(f"/projects/{project_id}/history", headers=headers).json()
    assert history["deployments"] == []
    assert client.get("/me/activity?kind=DEPLOYMENT", headers=headers).json()["total"] == 0
    for route in (f"/projects/{project_id}/history.csv", "/me/activity.csv?kind=DEPLOYMENT"):
        response = client.get(route, headers=headers)
        assert response.status_code == 200
        assert list(csv.DictReader(StringIO(response.text.lstrip("\ufeff")))) == []
    assert client.get(f"/deployments/{job_id}", headers=headers).status_code == 200
    with factory() as db, db.begin():
        job = db.get_one(Deployment, job_id)
        assert db.get_one(Approval, job.approval_id).status == ApprovalStatus.CONSUMED
        assert comparison_for(db, db.get_one(ReleaseRequest, request_id)).model_dump() == before
        job.archived_at = None
    assert len(client.get(f"/deployments?project_id={project_id}", headers=headers).json()) == 1
