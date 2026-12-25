from uuid import UUID

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.card_wire.protocol import card_uid
from app.models.oracle import OracleCard
from app.routers.pin_recovery import PROOF, REQUEST


def test_recovery_authority_rejects_wrong_role_session_card_and_invalid_proof(approval_setup):  # noqa: F811
    browser, engine, private, card_id, _ = approval_setup
    browser.app.state.settings.oracle_enabled = True
    from pathlib import Path

    browser.app.state.settings.oracle_authority_key_file = (
        Path(__file__).resolve().parents[3] / "data/backend-key.pem"
    )
    with Session(engine) as db, db.begin():
        db.add(OracleCard(card_id=card_id, pin_generation=0))
    admin = auth(browser, "admin", "recovery-intent")
    owner = auth(browser, "approver", "recovery-owner")
    user_id = browser.get("/me", headers=owner).json()["id"]
    path = f"/oracle/cards/{card_id}/pin-resets"
    assert browser.post(path, headers=owner, json={"reason": "forgot PIN"}).status_code == 403
    result = browser.post(path, headers=admin, json={"reason": "forgot PIN"})
    assert result.status_code == 200
    op = result.json()["id"]
    other = auth(browser, "admin", "other-session")
    assert browser.get(f"/oracle/pin-resets/{op}", headers=other).status_code == 403
    identity = (1).to_bytes(2, "big") + card_uid(card_id) + UUID(user_id).bytes
    raw = bytes.fromhex("ab" * 32 + "cd" * 32) + (0).to_bytes(4, "big")
    signature = private.sign(REQUEST + identity + raw, ec.ECDSA(hashes.SHA256()))
    request_hex = (raw + bytes([len(signature)]) + signature).hex()
    ticket_path = f"/oracle/pin-resets/{op}/ticket"
    assert (
        browser.post(ticket_path, headers=admin, json={"request_hex": "00" * 80}).status_code == 422
    )
    bad = bytearray.fromhex(request_hex)
    bad[-1] ^= 1
    assert (
        browser.post(ticket_path, headers=admin, json={"request_hex": bad.hex()}).status_code == 409
    )
    result = browser.post(ticket_path, headers=admin, json={"request_hex": request_hex})
    assert result.status_code == 200, result.text
    ticket = bytes.fromhex(result.json()["ticket_hex"])
    assert (
        browser.post(ticket_path, headers=admin, json={"request_hex": request_hex}).json()[
            "ticket_hex"
        ]
        == ticket.hex()
    )
    proof = (1).to_bytes(4, "big")
    sig = private.sign(PROOF + ticket + proof, ec.ECDSA(hashes.SHA256()))
    proof_hex = (proof + bytes([len(sig)]) + sig).hex()
    complete = f"/oracle/pin-resets/{op}/complete"
    assert browser.post(complete, headers=owner, json={"proof_hex": proof_hex}).status_code == 403
    assert browser.post(complete, headers=admin, json={"proof_hex": proof_hex}).status_code == 200
    assert browser.post(complete, headers=admin, json={"proof_hex": proof_hex}).status_code == 200
    assert browser.get("/oracle/pin-resets/" + op, headers=admin).json()["resume_only"]
