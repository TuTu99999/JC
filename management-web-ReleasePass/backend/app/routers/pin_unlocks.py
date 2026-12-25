"""Admin approves a retry unlock; the owner presents the card, PIN stays unchanged."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.card_wire.protocol import card_uid
from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.oracle import OracleOperation, OracleSession
from app.models.recovery import RecoveryRequest
from app.routers.pin_recovery import CardProof, RecoveryView, allowed, operation
from app.schemas.accounts import Input
from app.security.tokens import Authenticated, Database, Identity
from app.services.accounts import audit
from app.services.cards import get_key
from app.services.notifications import notify, notify_admins
from app.services.oracle_crypto import seal, sign_ticket, verify
from app.services.oracle_state import now, state

SUPPORT = b"RP/PIN-UNLOCK-SUPPORT/v1\0"
REQUEST = b"RP/PIN-UNLOCK-REQUEST/v1\0"
TICKET = b"RP/PIN-UNLOCK/v1\0"
PROOF = b"RP/PIN-UNLOCK-PROOF/v1\0"
router = APIRouter(prefix="/oracle", tags=["PIN retry unlock"])


class UnlockCardRequest(Input):
    request_hex: Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){49,121}$")]


def owned_operation(
    db: Session,
    settings: Settings,
    identity: Identity,
    operation_id: str,
    *,
    allow_completed: bool = False,
) -> tuple[OracleOperation, dict[str, Any]]:
    rr = db.scalar(select(RecoveryRequest).where(RecoveryRequest.operation_id == operation_id))
    if rr is None or rr.purpose != "PIN_UNLOCK" or rr.owner_id != identity.user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Owner request and unlock approval required.")
    return operation(
        db, settings, identity, operation_id, "PIN_UNLOCK", allow_completed=allow_completed
    )


@router.get("/pin-unlocks/{operation_id}", response_model=RecoveryView)
def read_unlock(
    db: Database, identity: Authenticated, request: Request, operation_id: str
) -> RecoveryView:
    row, data = owned_operation(
        db, request.app.state.settings, identity, operation_id, allow_completed=True
    )
    if not data.get("ticket_hex") and row.expires_at <= now():
        raise ApiError(409, ErrorCode.INVALID_STATE, "Unlock approval expired.")
    return RecoveryView(
        id=row.id,
        card_id=row.card_id,
        expires_at=row.expires_at,
        resume_only=bool(data.get("ticket_hex")),
        purpose="PIN_UNLOCK",
    )


@router.post("/pin-unlocks/{operation_id}/ticket")
def unlock_ticket(
    db: Database,
    identity: Authenticated,
    request: Request,
    operation_id: str,
    body: UnlockCardRequest,
) -> dict[str, str]:
    settings = request.app.state.settings
    row, data = owned_operation(db, settings, identity, operation_id)
    card = allowed(db, row.card_id)
    native = state(db, card.id, lock=True)
    if not native.pin_unlock_supported:
        raise ApiError(409, ErrorCode.CARD_UPGRADE_REQUIRED, "Separate retry unlock unsupported.")
    raw = bytes.fromhex(body.request_hex)
    if len(raw) != 41 + raw[40] or not 8 <= raw[40] <= 80:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Malformed unlock card request.")
    if data["key_version"] != card.key_version:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card key changed.")
    identity_bytes = (
        card.key_version.to_bytes(2, "big") + card_uid(card.id) + UUID(card.owner_id).bytes
    )
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        raw[41:].hex(),
        REQUEST + identity_bytes + raw[:40],
    )
    generation = int.from_bytes(raw[32:36], "big")
    counter = int.from_bytes(raw[36:40], "big")
    if generation != native.pin_generation or counter != native.pin_unlock_counter:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Reconcile card PIN/unlock state first.")
    if counter >= 0xFFFFFFFF:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Unlock counter exhausted.")
    if data.get("ticket_hex") and data.get("request_hex") == body.request_hex.lower():
        ticket = bytes.fromhex(data["ticket_hex"])
    else:
        issued = now()
        expires = min(row.expires_at, issued + 60)
        ticket = (
            TICKET
            + identity_bytes[2:]
            + identity_bytes[:2]
            + raw[32:40]
            + issued.to_bytes(8, "big")
            + expires.to_bytes(8, "big")
            + UUID(row.id).bytes
            + raw[:32]
        )
        row.payload = seal(
            settings,
            "operation",
            row.id,
            data
            | {
                "ticket_hex": ticket.hex(),
                "request_hex": body.request_hex.lower(),
                "generation": generation,
                "unlock_counter": counter,
            },
        )
        rr = db.scalar(
            select(RecoveryRequest).where(RecoveryRequest.operation_id == row.id).with_for_update()
        )
        if rr is None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Unlock request missing.")
        rr.status = "ISSUED"
    db.commit()
    return sign_ticket(settings, ticket)


@router.get("/pin-unlocks/{operation_id}/replay-ticket")
def replay_ticket(
    db: Database, identity: Authenticated, request: Request, operation_id: str
) -> dict[str, Any]:
    row, data = owned_operation(
        db, request.app.state.settings, identity, operation_id, allow_completed=True
    )
    card = allowed(db, row.card_id)
    if data["key_version"] != card.key_version or not data.get("ticket_hex"):
        return {"available": False}
    return {
        "available": True,
        "card_id": card.id,
        **sign_ticket(request.app.state.settings, bytes.fromhex(data["ticket_hex"])),
    }


@router.post("/pin-unlocks/{operation_id}/complete")
def complete_unlock(
    db: Database,
    identity: Authenticated,
    request: Request,
    operation_id: str,
    body: CardProof,
) -> dict[str, Any]:
    settings = request.app.state.settings
    row, data = owned_operation(db, settings, identity, operation_id, allow_completed=True)
    card = allowed(db, row.card_id)
    if data["key_version"] != card.key_version or not data.get("ticket_hex"):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Unlock ticket unavailable.")
    proof = bytes.fromhex(body.proof_hex)
    if len(proof) != 5 + proof[4] or not 8 <= proof[4] <= 80:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Malformed unlock receipt.")
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        proof[5:].hex(),
        PROOF + bytes.fromhex(data["ticket_hex"]) + proof[:4],
    )
    counter = int.from_bytes(proof[:4], "big")
    native = state(db, card.id, lock=True)
    if counter != data["unlock_counter"] + 1 or native.pin_generation != data["generation"]:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Unlock/PIN generation changed.")
    if row.consumed_at is None:
        if native.pin_unlock_counter != data["unlock_counter"]:
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Unlock already superseded.")
        native.pin_unlock_counter = counter
        db.execute(delete(OracleSession).where(OracleSession.card_id == card.id))
        row.consumed_at = now()
        rr = db.scalar(
            select(RecoveryRequest).where(RecoveryRequest.operation_id == row.id).with_for_update()
        )
        if rr is None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Unlock request missing.")
        rr.status = "COMPLETED"
        rr.version += 1
        card.version += 1
        notify(db, card.owner_id, "Thẻ đã được mở khóa", "Tiếp tục dùng PIN cũ.", "/my-card")
        notify_admins(db, "Mở khóa thẻ hoàn tất", "PIN và dữ liệu được giữ nguyên.", "/admin/cards")
        audit(
            db,
            request,
            identity.user.id,
            "card.pin_unlocked",
            "card",
            card.id,
            payload={"operation_id": row.id, "unlock_counter": counter},
        )
    elif native.pin_unlock_counter != counter:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "A newer unlock superseded this receipt.")
    db.commit()
    return {
        "card_id": card.id,
        "unlocked": True,
        "unlock_counter": str(counter),
        "pin_generation": native.pin_generation,
        "pin_unchanged": True,
    }
