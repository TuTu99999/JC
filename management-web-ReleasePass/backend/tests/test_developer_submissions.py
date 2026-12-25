from concurrent.futures import ThreadPoolExecutor
from time import time
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from submission_support import developer_card, signed_submission
from test_approvals import approval_setup, auth, completion_body, signing_body  # noqa: F401

from app.card_wire.protocol import AUTH_PROOF_DOMAIN
from app.models.accounts import Membership, Role
from app.models.approvals import Approval
from app.models.cards import Card, CardKey, CardStatus
from app.models.oracle import OracleCard, OracleOperation
from app.models.releases import ReleaseRequest, RequestStatus
from app.models.submissions import DeveloperSubmission
from app.services.oracle_crypto import unseal


@pytest.fixture
def submission(approval_setup):  # noqa: F811
    client, engine, approver_key, approver_card, request_id = approval_setup
    developer = auth(client, "developer", "developer-submit-test")
    with Session(engine) as db, db.begin():
        db.get_one(ReleaseRequest, request_id).status = RequestStatus.DRAFT
    card_id, key = developer_card(client, engine, developer)
    return client, engine, developer, request_id, card_id, key, approver_key, approver_card


def send(client, headers, request_id, body, action="submit", idem=None):
    return client.post(
        f"/release-requests/{request_id}/{action}",
        headers={**headers, "Idempotency-Key": idem or str(uuid4())},
        json=body,
    )


def test_unsigned_invalid_and_separate_approver_confirmation(submission):
    client, engine, dev, rid, card, key, approver_key, approver_card = submission
    assert send(client, dev, rid, {"revision": 1}).status_code == 422
    body = signed_submission(client, engine, dev, rid)
    invalid = {**body, "signature_hex": "00" * 64}
    assert send(client, dev, rid, invalid).status_code == 409
    reviewer = auth(client, "approver", "approver-confirmation-test")
    assert send(client, reviewer, rid, body).status_code == 403
    other_session = auth(client, "developer", "developer-second-session")
    assert send(client, other_session, rid, body, idem="successful-confirmation").status_code == 403
    result = send(client, dev, rid, body, idem="successful-confirmation")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["status"] == "PENDING_APPROVAL"
    assert data["developer_confirmation"]["card_id"] == card
    assert data["signed_approver_ids"] == []
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Approval)) == 0
        evidence = db.get_one(DeveloperSubmission, body["confirmation_id"])
        stored = unseal(
            client.app.state.settings,
            "developer-submission",
            evidence.operation_id,
            evidence.evidence,
        )
        assert stored["descriptor"]["artifact_sha256"]
        key.public_key().verify(
            bytes.fromhex(stored["signature_hex"]),
            AUTH_PROOF_DOMAIN + bytes.fromhex(stored["ticket_hex"]),
            ec.ECDSA(hashes.SHA256()),
        )
    assert send(client, dev, rid, body, idem="successful-confirmation").json() == data
    assert send(client, dev, rid, body).status_code == 409
    assert send(client, other_session, rid, body, idem="successful-confirmation").status_code == 409
    challenge = client.post(
        f"/release-requests/{rid}/signing-challenges",
        headers=reviewer,
        json=signing_body(client, reviewer, rid, approver_card),
    )
    assert challenge.status_code == 200, challenge.text
    approved = client.post(
        f"/signing-challenges/{challenge.json()['id']}/complete",
        headers=reviewer,
        json=completion_body(challenge.json(), approver_key),
    )
    assert approved.status_code == 200, approved.text
    assert client.get(f"/release-requests/{rid}", headers=dev).json()["status"] == "APPROVED"


@pytest.mark.parametrize(
    "change",
    ["revision", "reason", "artifact", "revoked", "key", "pin", "generation", "expired", "role"],
)
def test_stale_or_unavailable_confirmation_is_rejected(submission, change):
    client, engine, dev, rid, card_id, *_ = submission
    body = signed_submission(client, engine, dev, rid)
    with Session(engine) as db, db.begin():
        row = db.get_one(ReleaseRequest, rid)
        card = db.get_one(Card, card_id)
        if change == "revision":
            row.revision += 1
        elif change == "reason":
            row.reason = "Different content"
        elif change == "artifact":
            from app.models.inventory import Artifact

            db.get_one(Artifact, row.artifact_id).sha256 = "c" * 64
        elif change == "revoked":
            card.status = CardStatus.REVOKED
        elif change == "key":
            db.get_one(CardKey, (card_id, 1)).expires_at = int(time()) - 1
        elif change == "pin":
            card.pin_expires_at = int(time()) - 1
        elif change == "generation":
            db.get_one(OracleCard, card_id).pin_generation += 1
        elif change == "expired":
            db.get_one(OracleOperation, body["confirmation_id"]).expires_at = int(time()) - 1
        elif change == "role":
            db.delete(db.get_one(Membership, (row.project_id, row.requester_id, Role.DEVELOPER)))
    blocked = send(client, dev, rid, body)
    assert blocked.status_code in (403, 409), blocked.text
    with Session(engine) as db:
        assert db.get(DeveloperSubmission, body["confirmation_id"]) is None
        assert db.get_one(ReleaseRequest, rid).status == RequestStatus.DRAFT


def test_cross_request_auth_proof_and_concurrent_replay(submission):
    client, engine, dev, rid, card_id, key, *_ = submission
    normal = client.post(f"/oracle/cards/{card_id}/auth-challenges", headers=dev).json()
    sig = key.sign(
        AUTH_PROOF_DOMAIN + bytes.fromhex(normal["ticket_hex"]), ec.ECDSA(hashes.SHA256())
    ).hex()
    assert (
        send(
            client, dev, rid, {"revision": 1, "confirmation_id": normal["id"], "signature_hex": sig}
        ).status_code
        == 409
    )
    body = signed_submission(client, engine, dev, rid)
    assert (
        client.post(
            f"/oracle/card-auth-challenges/{body['confirmation_id']}/complete",
            headers=dev,
            json={"signature_hex": body["signature_hex"]},
        ).status_code
        == 409
    )
    with Session(engine, expire_on_commit=False) as db, db.begin():
        original = db.get_one(ReleaseRequest, rid)
        copy = ReleaseRequest(
            **{
                field: getattr(original, field)
                for field in (
                    "project_id",
                    "requester_id",
                    "approver_id",
                    "artifact_id",
                    "environment_id",
                    "device_id",
                    "action",
                    "reason",
                    "created_at",
                    "updated_at",
                )
            },
            revision=1,
            status=RequestStatus.DRAFT,
        )
        db.add(copy)
        db.flush()
        copy_id = copy.id
    assert send(client, dev, copy_id, body).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: send(client, dev, rid, body), range(2)))
    assert sorted(response.status_code for response in results) == [200, 409]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(DeveloperSubmission)) == 1


def test_resubmission_requires_new_signature_and_revision(submission):
    client, engine, dev, rid, *_ = submission
    body = signed_submission(client, engine, dev, rid)
    assert send(client, dev, rid, body).status_code == 200
    with Session(engine) as db, db.begin():
        db.get_one(ReleaseRequest, rid).approval_round_invalidated = True
    assert send(client, dev, rid, body, "resubmit").status_code == 409
    new = signed_submission(client, engine, dev, rid, action="resubmit")
    result = send(client, dev, rid, new, "resubmit")
    assert result.status_code == 200, result.text
    assert result.json()["revision"] == 2
    assert result.json()["developer_confirmation"]["card_id"]
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(DeveloperSubmission)) == 2
