from hashlib import sha256
from secrets import token_hex
from uuid import UUID

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from sqlalchemy.orm import Session

from app.card_wire.protocol import card_uid
from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.cards import Card
from app.models.recovery import RecoverySecret
from app.services.oracle_crypto import seal, unseal

PUBLIC = b"RP/RECOVERY-PUBLIC/v1\0"
SET = b"RP/RECOVERY-SET/v1\0"
RESET_V2 = b"RP/PIN-RESET/v2\0"


def identity_bytes(card: Card) -> bytes:
    return card.key_version.to_bytes(2, "big") + card_uid(card.id) + UUID(card.owner_id).bytes


def encrypt_transport(public: str, plain: bytes) -> bytes:
    raw = bytes.fromhex(public)
    key = rsa.RSAPublicNumbers(
        int.from_bytes(raw[256:], "big"), int.from_bytes(raw[:256], "big")
    ).public_key()
    return key.encrypt(
        plain,
        padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
    )


def recovery_transport(
    db: Session, settings: Settings, card: Card, operation_id: str
) -> tuple[bytes, bytes]:
    row = db.get(RecoverySecret, card.id, with_for_update=True)
    if row is None or not row.provisioned or row.version >= 32766:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card recovery custody unavailable.")
    data = unseal(settings, "recovery-secret", row.card_id, row.payload)
    if data.get("pending_operation") not in (None, operation_id):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Reconcile the previous recovery first.")
    if not data.get("pending"):
        data["pending"] = token_hex(32)
        data["pending_operation"] = operation_id
        row.payload = seal(settings, "recovery-secret", row.card_id, data)
    plain = (
        bytes.fromhex(data["current"])
        + bytes.fromhex(data["pending"])
        + card_uid(card.id)
        + row.version.to_bytes(4, "big")
    )
    ciphertext = encrypt_transport(row.public_key_hex, plain)
    return row.version.to_bytes(4, "big") + sha256(ciphertext).digest(), ciphertext


def finish_custody(db: Session, settings: Settings, card_id: str, operation_id: str) -> None:
    row = db.get(RecoverySecret, card_id, with_for_update=True)
    if row is None:
        return
    data = unseal(settings, "recovery-secret", row.card_id, row.payload)
    if data.get("pending_operation") != operation_id or not data.get("pending"):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery custody differs.")
    row.payload = seal(settings, "recovery-secret", row.card_id, {"current": data["pending"]})
    row.version += 1
