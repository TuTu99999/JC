from hashlib import sha256
from secrets import token_hex
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import StringConstraints
from sqlalchemy import select

from app.errors import ApiError, ErrorCode
from app.models.cards import Enrollment
from app.models.recovery import RecoverySecret
from app.routers.pin_recovery import allowed
from app.schemas.accounts import Input
from app.security.tokens import CardEnroller, Database
from app.services.accounts import audit
from app.services.cards import get_key
from app.services.oracle_crypto import seal, sign_ticket, unseal, verify
from app.services.oracle_state import now
from app.services.recovery_custody import PUBLIC, SET, encrypt_transport, identity_bytes

router = APIRouter(prefix="/oracle", tags=["Recovery custody"])


class RecoveryKey(Input):
    public_proof_hex: Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){269,341}$")]


class ProvisionProof(Input):
    signature_hex: Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){8,80}$")]


@router.post("/cards/{card_id}/recovery-provision")
def provision(
    db: Database, admin: CardEnroller, request: Request, card_id: str, body: RecoveryKey
) -> dict[str, str]:
    card = allowed(db, card_id)
    enrollment = db.scalar(
        select(Enrollment).where(Enrollment.card_id == card.id, Enrollment.admin_id == admin.id)
    )
    if (
        enrollment is None
        or enrollment.completed_at is None
        or enrollment.completed_at + 900 < now()
    ):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the enrolling actor can provision recovery.")
    raw = bytes.fromhex(body.public_proof_hex)
    if len(raw) != 261 + int.from_bytes(raw[259:261], "big") or raw[256:259] != b"\x01\x00\x01":
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Invalid recovery encryption key.",
            details={
                "bytes": len(raw),
                "signature_bytes": int.from_bytes(raw[259:261], "big"),
                "exponent": raw[256:259].hex(),
            },
        )
    settings = request.app.state.settings
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        raw[261:].hex(),
        PUBLIC + identity_bytes(card) + raw[:259],
    )
    row = db.get(RecoverySecret, card.id, with_for_update=True)
    if row is None:
        secret = token_hex(32)
        blob = encrypt_transport(
            raw[:259].hex(), bytes.fromhex(secret) + identity_bytes(card)[2:18] + bytes(4)
        )
        ticket = SET + identity_bytes(card) + bytes(4) + sha256(blob).digest()
        data = {
            "current": secret,
            "provision_ciphertext": blob.hex(),
            "provision_ticket": ticket.hex(),
        }
        row = RecoverySecret(
            card_id=card.id,
            public_key_hex=raw[:259].hex(),
            payload=seal(settings, "recovery-secret", card.id, data),
            version=0,
            provisioned=False,
        )
        db.add(row)
    else:
        if row.public_key_hex != raw[:259].hex() or row.version != 0:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery key already provisioned.")
        data = unseal(settings, "recovery-secret", card.id, row.payload)
    result = sign_ticket(settings, bytes.fromhex(data["provision_ticket"])) | {
        "ciphertext_hex": data["provision_ciphertext"]
    }
    audit(db, request, admin.id, "card.recovery_custody_prepared", "card", card.id)
    db.commit()
    return result


@router.post("/cards/{card_id}/recovery-provision/complete")
def provision_complete(
    db: Database, admin: CardEnroller, request: Request, card_id: str, body: ProvisionProof
) -> dict[str, bool]:
    card = allowed(db, card_id)
    enrollment = db.scalar(
        select(Enrollment.id).where(Enrollment.card_id == card.id, Enrollment.admin_id == admin.id)
    )
    if enrollment is None:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Different enrolling Admin.")
    row = db.get(RecoverySecret, card.id, with_for_update=True)
    if row is None:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery not prepared.")
    data = unseal(request.app.state.settings, "recovery-secret", card.id, row.payload)
    if row.version != 0 or not data.get("provision_ticket"):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Provisioning has already advanced.")
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        body.signature_hex,
        SET + bytes.fromhex(data["provision_ticket"]),
    )
    row.provisioned = True
    audit(db, request, admin.id, "card.recovery_custody_provisioned", "card", card.id)
    db.commit()
    return {"provisioned": True}
