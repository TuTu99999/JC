"""Test-only card keys. Production never receives or creates card private keys."""

from hashlib import sha256
from time import time
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.card_wire.protocol import AUTH_PROOF_DOMAIN
from app.models.cards import Card, CardKey, CardStatus
from app.models.oracle import OracleCard


def developer_card(client, engine, headers):
    settings = client.app.state.settings
    settings.oracle_enabled = True
    if settings.oracle_authority_key_file is None:
        path = settings.apk_storage_dir / "submission-authority-test.pem"
        path.parent.mkdir(parents=True, exist_ok=True)
        authority = ec.generate_private_key(ec.SECP256R1())
        path.write_bytes(
            authority.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        settings.oracle_authority_key_file = path
    owner_id = client.get("/me", headers=headers).json()["id"]
    if not hasattr(client, "submission_test_keys"):
        client.submission_test_keys = {}
    if owner_id in client.submission_test_keys:
        return client.submission_test_keys[owner_id]
    key = ec.generate_private_key(ec.SECP256R1())
    point = (
        key.public_key()
        .public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        .hex()
    )
    with Session(engine) as db, db.begin():
        card = db.scalar(
            select(Card).where(
                Card.owner_id == owner_id,
                Card.status == CardStatus.ACTIVE,
            )
        )
        if card is None:
            card = Card(
                owner_id=owner_id,
                status=CardStatus.ACTIVE,
                pin_changed_at=int(time()),
                pin_expires_at=int(time()) + 3600,
                key_validity_days=365,
                pin_validity_days=180,
            )
            db.add(card)
            db.flush()
            db.add(
                CardKey(
                    card_id=card.id,
                    key_version=1,
                    public_key_hex=point,
                    fingerprint=sha256(bytes.fromhex(point)).hexdigest(),
                    valid_from=int(time()),
                    expires_at=int(time()) + 3600,
                )
            )
            db.add(OracleCard(card_id=card.id))
        else:
            raise AssertionError("Do not replace an existing card key in a test")
        card_id = card.id
    client.submission_test_keys[owner_id] = (card_id, key)
    return card_id, key


def signed_submission(client, engine, headers, request_id, revision=1, action="submit"):
    _, key = developer_card(client, engine, headers)
    prepared = client.post(
        f"/release-requests/{request_id}/submission-challenges",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={"revision": revision, "action": action},
    )
    assert prepared.status_code == 200, prepared.text
    ticket = client.get(f"/submission-challenges/{prepared.json()['id']}", headers=headers)
    assert ticket.status_code == 200, ticket.text
    data = ticket.json()
    signature = key.sign(
        AUTH_PROOF_DOMAIN + bytes.fromhex(data["ticket_hex"]), ec.ECDSA(hashes.SHA256())
    )
    return {"revision": revision, "confirmation_id": data["id"], "signature_hex": signature.hex()}
