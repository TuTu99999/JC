from secrets import token_bytes
from uuid import UUID, uuid4

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_owner_recovery import prepare

from app.card_wire.protocol import card_uid
from app.models.cards import Card
from app.models.oracle import OracleCard
from app.models.recovery import RecoverySecret
from app.routers.pin_unlocks import PROOF, REQUEST


def test_unlock_approval_is_distinct_owner_bound_and_keeps_pin_dates_keys_and_custody(
    approval_setup,  # noqa: F811
):  # noqa: F811
    api, engine, cid, uid, admin, owner, other = prepare(approval_setup)
    key = approval_setup[2]
    with Session(engine) as db, db.begin():
        card = db.get_one(Card, cid)
        before = (card.pin_changed_at, card.pin_expires_at, card.key_version)
        custody = db.get_one(RecoverySecret, cid).payload
        db.get_one(OracleCard, cid).pin_unlock_supported = True

    def post(url, body, who=owner):
        return api.post(url, headers=who | {"Idempotency-Key": str(uuid4())}, json=body)

    endpoint = f"/oracle/cards/{cid}/pin-recovery-requests"
    body = {"reason": "Locked; I remember my PIN", "purpose": "PIN_UNLOCK"}
    assert post(endpoint, body, other).status_code == 403
    response = post(endpoint, body)
    assert response.status_code == 200, response.text
    rr = response.json()
    assert rr["purpose"] == "PIN_UNLOCK"
    assert post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {}).status_code == 409
    decision = f"/oracle/pin-recovery-requests/{rr['id']}/decision"
    assert post(decision, {"expected_version": 1, "approve": True}).status_code == 403
    assert post(decision, {"expected_version": 1, "approve": True}, admin).status_code == 200
    op = post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {}).json()
    assert op["purpose"] == "PIN_UNLOCK"
    base = f"/oracle/pin-unlocks/{op['id']}"
    assert api.get(base, headers=admin).status_code == 403
    assert api.get(f"/oracle/pin-resets/{op['id']}", headers=owner).status_code == 409
    identity = b"\x00\x01" + card_uid(cid) + UUID(uid).bytes
    raw = token_bytes(32) + bytes(8)
    signature = key.sign(REQUEST + identity + raw, ec.ECDSA(hashes.SHA256()))
    response = post(
        base + "/ticket", {"request_hex": (raw + bytes([len(signature)]) + signature).hex()}
    )
    assert response.status_code == 200, response.text
    ticket = bytes.fromhex(response.json()["ticket_hex"])
    counter = (1).to_bytes(4, "big")
    signature = key.sign(PROOF + ticket + counter, ec.ECDSA(hashes.SHA256()))
    proof = (counter + bytes([len(signature)]) + signature).hex()
    assert post(base + "/complete", {"proof_hex": proof}, other).status_code == 403
    for _ in range(2):
        response = post(base + "/complete", {"proof_hex": proof})
        assert response.status_code == 200, response.text
        assert response.json()["pin_unchanged"] is True
    with Session(engine) as db:
        card = db.get_one(Card, cid)
        assert (card.pin_changed_at, card.pin_expires_at, card.key_version) == before
        assert db.get_one(OracleCard, cid).pin_generation == 0
        assert db.get_one(OracleCard, cid).pin_unlock_counter == 1
        assert db.get_one(RecoverySecret, cid).payload == custody
    rows = api.get("/oracle/pin-recovery-requests", headers=owner).json()["items"]
    assert rows[0]["status"] == "COMPLETED" and rows[0]["purpose"] == "PIN_UNLOCK"
    assert post(endpoint, {"reason": "Forgot PIN", "purpose": "PIN_RESET"}).status_code == 200


def test_legacy_card_unlock_is_explicitly_unsupported_without_changing_it(approval_setup):  # noqa: F811
    api, engine, cid, _, _, owner, _ = prepare(approval_setup)
    response = api.post(
        f"/oracle/cards/{cid}/pin-recovery-requests",
        headers=owner | {"Idempotency-Key": str(uuid4())},
        json={"purpose": "PIN_UNLOCK", "reason": "Remember old PIN"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CARD_UPGRADE_REQUIRED"
    with Session(engine) as db:
        assert db.get_one(OracleCard, cid).pin_unlock_counter == 0
        assert db.get_one(OracleCard, cid).pin_generation == 0
