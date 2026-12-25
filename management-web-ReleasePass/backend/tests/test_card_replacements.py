from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import User
from app.models.cards import Card


def test_replacement_requires_admin_current_export_and_preserves_source(approval_setup):  # noqa: F811
    client, engine, _, card_id, _ = approval_setup
    path = f"/cards/{card_id}/replacement"
    admin = auth(client, "admin", "replace-authorize")
    owner = auth(client, "approver", "replace-owner")
    developer = auth(client, "developer", "replace-developer")
    source = client.get(f"/cards/{card_id}", headers=admin).json()
    body = {
        "expected_version": source["version"],
        "expected_sign_counter": "0",
        "reason": "Verified encrypted export",
    }
    assert client.post(path, json=body).status_code == 401
    for headers in (owner, developer):
        assert client.post(path, headers=headers, json=body).status_code == 403
    assert client.post(path, headers=admin, json=body | {"pin": "123456"}).status_code == 422
    for changes in ({"expected_version": 999}, {"expected_sign_counter": "1"}):
        assert client.post(path, headers=admin, json=body | changes).status_code == 409
    assert (
        client.post(
            path, headers=admin, json=body | {"expected_sign_counter": str(2**64)}
        ).status_code
        == 422
    )
    assert client.get(f"/cards/{card_id}", headers=admin).json() == source
    response = client.post(path, headers=admin, json=body)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "REVOKED"
    assert response.json()["fingerprint"] == source["fingerprint"]
    assert response.json()["last_sign_counter"] == "0"
    assert client.post(path, headers=admin, json=body).json() == response.json()
    assert client.get("/me", headers=owner).json()["card_activation_required"]
    with Session(engine) as db:
        assert db.get_one(Card, card_id).owner_id == client.get("/me", headers=owner).json()["id"]
        assert (
            db.query(User).filter_by(username="developer").one().card_activation_required is False
        )
    own = client.post(
        "/cards/enrollments",
        headers=owner,
        json={"user_id": source["owner_id"], "pin_validity_days": 90, "key_validity_days": 365},
    )
    assert own.status_code == 200, own.text
    assert own.json()["card_id"] != card_id


def test_concurrent_replacement_authorizations_only_retire_once(approval_setup):  # noqa: F811
    client, _, _, card_id, _ = approval_setup
    admin = auth(client, "admin", "replace-race")
    source = client.get(f"/cards/{card_id}", headers=admin).json()
    body = {
        "expected_version": source["version"],
        "expected_sign_counter": "0",
        "reason": "Checked source export",
    }

    def authorize(index):
        return client.post(
            f"/cards/{card_id}/replacement",
            json=body,
            headers=admin | {"Idempotency-Key": f"replace-parallel-{index}"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(authorize, (1, 2)))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert client.get(f"/cards/{card_id}", headers=admin).json()["version"] == source["version"] + 1


def test_started_deployment_blocks_replacement_without_touching_source(approval_setup):  # noqa: F811
    from test_approvals import completion_body, signing_body

    from app.models.releases import Deployment, DeploymentStatus

    client, engine, private, card_id, request_id = approval_setup
    owner = auth(client, "approver", "replacement-sign")
    challenge = client.post(
        f"/release-requests/{request_id}/signing-challenges",
        headers=owner,
        json=signing_body(client, owner, request_id, card_id),
    )
    assert challenge.status_code == 200
    completed = client.post(
        f"/signing-challenges/{challenge.json()['id']}/complete",
        headers=owner,
        json=completion_body(challenge.json(), private),
    )
    assert completed.status_code == 200
    runner = client.get(f"/release-requests/{request_id}", headers=owner).json()["device_id"]
    from app.models.inventory import Device

    with Session(engine) as db:
        runner_id = db.get_one(Device, runner).runner_id
    prepared = client.post(
        "/deployments/prepare",
        headers=auth(client, "deployer", "replacement-prepare"),
        json={"approval_id": completed.json()["id"], "runner_id": runner_id},
    )
    assert prepared.status_code == 200, prepared.text
    with Session(engine) as db, db.begin():
        db.get_one(Deployment, prepared.json()["id"]).status = DeploymentStatus.UNKNOWN
    admin = auth(client, "admin", "blocked-replacement")
    source = client.get(f"/cards/{card_id}", headers=admin).json()
    response = client.post(
        f"/cards/{card_id}/replacement",
        headers=admin,
        json={
            "expected_version": source["version"],
            "expected_sign_counter": source["last_sign_counter"],
            "reason": "Checked card export",
        },
    )
    assert response.status_code == 409
    assert client.get(f"/cards/{card_id}", headers=admin).json() == source
    assert not client.get("/me", headers=owner).json()["card_activation_required"]
