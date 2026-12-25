from concurrent.futures import ThreadPoolExecutor
from time import time
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import User
from app.models.cards import Card, CardStatus
from app.models.oracle import OracleCard
from app.models.recovery import RecoveryRequest, RecoverySecret
from app.services.oracle_crypto import seal


def prepare(setup):
    api, engine, _, cid, _ = setup
    with Session(engine) as db, db.begin():
        card = db.get_one(Card, cid)
        db.add(OracleCard(card_id=cid, applet_version=3, pin_generation=0, grant_sequence="0"))
        db.add(
            RecoverySecret(
                card_id=cid,
                public_key_hex="00" * 259,
                payload=seal(
                    api.app.state.settings, "recovery-secret", cid, {"current": "11" * 32}
                ),
                version=0,
                provisioned=True,
            )
        )
        uid = card.owner_id
    return (
        api,
        engine,
        cid,
        uid,
        auth(api, "admin", "recovery-admin"),
        auth(api, "approver", "recovery-owner"),
        auth(api, "developer", "recovery-other"),
    )


def test_owner_admin_boundaries_rejection_self_approval_and_encrypted_reason(approval_setup):  # noqa: F811
    api, engine, cid, uid, admin, owner, other = prepare(approval_setup)
    path = f"/oracle/cards/{cid}/pin-recovery-requests"
    assert (
        api.post(
            path, headers=other | {"Idempotency-Key": str(uuid4())}, json={"reason": "Wrong owner"}
        ).status_code
        == 403
    )
    key = str(uuid4())
    headers = owner | {"Idempotency-Key": key}
    response = api.post(path, headers=headers, json={"reason": "Forgot my PIN"})
    assert response.status_code == 200, response.text
    rid = response.json()["id"]
    assert api.post(path, headers=headers, json={"reason": "Forgot my PIN"}).json()["id"] == rid
    assert (
        api.post(
            path, headers=owner | {"Idempotency-Key": str(uuid4())}, json={"reason": "Duplicate"}
        ).status_code
        == 409
    )
    assert not api.get("/oracle/pin-recovery-requests", headers=other).json()["items"]
    assert (
        api.post(
            f"/oracle/pin-recovery-requests/{rid}/open",
            headers=owner | {"Idempotency-Key": str(uuid4())},
            json={},
        ).status_code
        == 409
    )
    with Session(engine) as db, db.begin():
        db.get_one(User, uid).is_admin = True
    assert (
        api.post(
            f"/oracle/pin-recovery-requests/{rid}/decision",
            headers=owner | {"Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "approve": True},
        ).status_code
        == 403
    )
    response = api.post(
        f"/oracle/pin-recovery-requests/{rid}/decision",
        headers=admin | {"Idempotency-Key": str(uuid4())},
        json={"expected_version": 1, "approve": False},
    )
    assert response.status_code == 200 and response.json()["status"] == "REJECTED"
    assert (
        api.post(
            f"/oracle/pin-recovery-requests/{rid}/open",
            headers=owner | {"Idempotency-Key": str(uuid4())},
            json={},
        ).status_code
        == 409
    )
    with engine.connect() as conn:
        assert conn.scalar(
            text("SELECT reason FROM pin_recovery_requests WHERE id=:id"), {"id": rid}
        ).startswith("rpf1:")


def test_concurrent_requests_and_approvals_only_one_wins(approval_setup):  # noqa: F811
    api, engine, cid, uid, admin, owner, other = prepare(approval_setup)

    def create(_):
        return api.post(
            f"/oracle/cards/{cid}/pin-recovery-requests",
            headers=owner | {"Idempotency-Key": str(uuid4())},
            json={"reason": "Forgot PIN"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(create, range(2))) == [200, 409]
    rid = api.get("/oracle/pin-recovery-requests", headers=owner).json()["items"][0]["id"]

    def decide(approve):
        return api.post(
            f"/oracle/pin-recovery-requests/{rid}/decision",
            headers=admin | {"Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "approve": approve},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, (True, False))) == [200, 409]


def test_daily_recovery_limit_does_not_revoke_card_and_legacy_card_unchanged(approval_setup):  # noqa: F811
    api, engine, _, cid, _ = approval_setup
    owner = auth(api, "approver", "legacy-recovery")
    assert api.get(f"/oracle/cards/{cid}/recovery-capability", headers=owner).json() == {
        "supported": False, "unlock_supported": False
    }
    api, engine, cid, uid, admin, owner, other = prepare(approval_setup)
    with Session(engine) as db, db.begin():
        for _ in range(3):
            db.add(
                RecoveryRequest(
                    card_id=cid,
                    owner_id=uid,
                    reason="Completed recovery",
                    status="COMPLETED",
                    version=3,
                    created_at=int(time()),
                    expires_at=int(time()) + 900,
                )
            )
    r = api.post(
        f"/oracle/cards/{cid}/pin-recovery-requests",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json={"reason": "Fourth recovery"},
    )
    assert r.status_code == 429
    with Session(engine) as db:
        assert db.get_one(Card, cid).status == CardStatus.ACTIVE


def test_admin_renews_issued_request_without_choosing_pin(approval_setup):  # noqa: F811
    from app.models.oracle import OracleOperation

    api, engine, cid, uid, admin, owner, other = prepare(approval_setup)

    def post(path, body, headers):
        return api.post(path, headers=headers | {"Idempotency-Key": str(uuid4())}, json=body)

    row = post(f"/oracle/cards/{cid}/pin-recovery-requests", {"reason": "Forgot PIN"}, owner).json()
    path = f"/oracle/pin-recovery-requests/{row['id']}"
    assert (
        post(path + "/decision", {"expected_version": 1, "approve": True}, admin).status_code == 200
    )
    op = post(path + "/open", {}, owner).json()["id"]
    with Session(engine) as db, db.begin():
        request = db.get_one(RecoveryRequest, row["id"])
        request.status = "ISSUED"
        request.expires_at = int(time()) - 10
        db.get_one(OracleOperation, op).expires_at = int(time()) - 10
    renewed = post(path + "/decision", {"expected_version": 2, "approve": True}, admin)
    assert renewed.status_code == 200 and renewed.json()["status"] == "ISSUED"
    with Session(engine) as db:
        assert db.get_one(OracleOperation, op).expires_at > int(time())
