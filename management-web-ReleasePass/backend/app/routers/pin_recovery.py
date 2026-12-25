"""Admin-authorized same-card PIN recovery. PIN never enters backend requests."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.card_wire.protocol import card_uid
from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.accounts import Membership, Role, User
from app.models.cards import Card, CardStatus
from app.models.oracle import OracleOperation
from app.models.recovery import RecoveryRequest, RecoverySecret
from app.routers.inventory import Key
from app.schemas.accounts import Input
from app.security.tokens import Authenticated, Database, Identity, ManageCards
from app.services.accounts import audit
from app.services.cards import get_key
from app.services.notifications import notify, notify_admins
from app.services.oracle_crypto import seal, sign_ticket, verify
from app.services.oracle_state import create_operation, invalidate_card, now, state
from app.services.oracle_state import operation as legacy_operation
from app.services.recovery_custody import RESET_V2, finish_custody, recovery_transport

RESET = b"RP/PIN-RESET/v1\0"
REQUEST = b"RP/PIN-RESET-REQUEST/v1\0"
PROOF = b"RP/PIN-RESET-PROOF/v1\0"
router = APIRouter(prefix="/oracle", tags=["PIN recovery"])


class RecoveryInput(Input):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class RecoveryView(Input):
    purpose: Literal["PIN_RESET", "PIN_UNLOCK"] = "PIN_RESET"
    id: str
    card_id: str
    expires_at: int
    resume_only: bool = False


class CardRequest(Input):
    request_hex: Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){77,149}$")]


class CardProof(Input):
    proof_hex: Annotated[str, StringConstraints(pattern=r"^(?:[a-fA-F0-9]{2}){13,85}$")]


def allowed(db: Session, card_id: str) -> Card:
    card = db.get(Card, card_id, with_for_update=True)
    if card is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Card not found.")
    owner = db.get(User, card.owner_id)
    membership = db.scalar(
        select(Membership.user_id)
        .where(
            Membership.user_id == card.owner_id,
            Membership.role.in_((Role.DEVELOPER, Role.APPROVER)),
        )
        .limit(1)
    )
    if (
        card.status != CardStatus.ACTIVE
        or not owner
        or not owner.active
        or owner.archived_at is not None
        or membership is None
    ):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card/owner is not active.")
    state(db, card.id, lock=True)
    return card


def operation(
    db: Session,
    settings: Settings,
    identity: Identity,
    operation_id: str,
    kind: str,
    *,
    allow_completed: bool = False,
) -> tuple[OracleOperation, dict[str, Any]]:
    row = db.get(OracleOperation, operation_id)
    rr = db.scalar(select(RecoveryRequest).where(RecoveryRequest.operation_id == operation_id))
    if rr is None:
        if not identity.user.is_admin:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Admin approval and owner request required.")
        if row is not None:
            allowed(db, row.card_id)
        return legacy_operation(
            db, settings, identity, operation_id, kind, allow_completed=allow_completed
        )
    if rr.owner_id != identity.user.id or row is None:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Recovery belongs to the card owner.")
    allowed(db, rr.card_id)
    db.refresh(row, with_for_update=True)
    db.refresh(rr, with_for_update=True)
    if rr.status not in ("APPROVED", "ISSUED", "COMPLETED") or row.kind != kind:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery is closed.")
    if not allow_completed and (row.consumed_at is not None or rr.expires_at <= now()):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery is closed.")
    from app.services.oracle_crypto import unseal

    return row, unseal(settings, "operation", row.id, row.payload)


@router.post("/cards/{card_id}/pin-resets", response_model=RecoveryView)
def create_reset(
    db: Database,
    admin: ManageCards,
    identity: Authenticated,
    request: Request,
    card_id: str,
    body: RecoveryInput,
    key: Key,
) -> Response:
    def run() -> Response:
        if not request.app.state.settings.oracle_enabled:
            raise ApiError(503, ErrorCode.BACKEND_UNAVAILABLE, "Oracle integration is disabled.")
        card = allowed(db, card_id)
        if db.get(RecoverySecret, card.id) is not None:
            raise ApiError(
                403, ErrorCode.FORBIDDEN, "Admin only approves; owner must set the new PIN."
            )
        row = create_operation(
            db,
            request.app.state.settings,
            identity,
            card.id,
            "PIN_RESET",
            b"",
            min(now() + 300, identity.session.expires_at),
            reason=body.reason,
            key_version=card.key_version,
        )
        db.flush()
        audit(
            db,
            request,
            admin.id,
            "card.pin_reset_requested",
            "card",
            card.id,
            payload={"operation_id": row.id, "reason": body.reason},
        )
        return Response(
            RecoveryView(id=row.id, card_id=card.id, expires_at=row.expires_at).model_dump_json(),
            media_type="application/json",
        )

    return key.execute(f"user:{admin.id}", key.raw_body_hash or b"", run)


@router.get("/pin-resets/{operation_id}", response_model=RecoveryView)
def read_reset(
    db: Database, identity: Authenticated, request: Request, operation_id: str
) -> RecoveryView:
    row, data = operation(
        db, request.app.state.settings, identity, operation_id, "PIN_RESET", allow_completed=True
    )
    if not data.get("ticket_hex") and row.expires_at <= now():
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery request expired.")
    allowed(db, row.card_id)
    return RecoveryView(
        id=row.id,
        card_id=row.card_id,
        expires_at=row.expires_at,
        resume_only=bool(data.get("ticket_hex")),
    )


@router.post("/pin-resets/{operation_id}/ticket")
def reset_ticket(
    db: Database,
    identity: Authenticated,
    request: Request,
    operation_id: str,
    body: CardRequest,
) -> dict[str, str]:
    settings = request.app.state.settings
    row, data = operation(db, settings, identity, operation_id, "PIN_RESET")
    card = allowed(db, row.card_id)
    raw = bytes.fromhex(body.request_hex)
    if len(raw) != 69 + raw[68] or not 8 <= raw[68] <= 80:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Malformed card recovery request.")
    if data["key_version"] != card.key_version:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card key changed.")
    identity_bytes = (
        card.key_version.to_bytes(2, "big") + card_uid(card.id) + UUID(card.owner_id).bytes
    )
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        raw[69:].hex(),
        REQUEST + identity_bytes + raw[:68],
    )
    generation = int.from_bytes(raw[64:68], "big")
    native = state(db, card.id, lock=True)
    if generation != native.pin_generation:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Reconcile card PIN generation first.")
    expires = min(row.expires_at, now() + 60)
    secure = db.get(RecoverySecret, card.id) is not None
    ticket = (
        (RESET_V2 if secure else RESET)
        + identity_bytes[2:]
        + identity_bytes[:2]
        + raw[64:68]
        + now().to_bytes(8, "big")
        + expires.to_bytes(8, "big")
        + raw[:64]
    )
    if data.get("ticket_hex") and data.get("request_hex") == body.request_hex.lower():
        ticket = bytes.fromhex(data["ticket_hex"])
    else:
        if data.get("ticket_hex") and not secure:
            raise ApiError(
                409, ErrorCode.INVALID_STATE, "Different recovery challenge already bound."
            )
        if secure:
            extension, ciphertext = recovery_transport(db, settings, card, row.id)
            ticket += extension
            data["ciphertext_hex"] = ciphertext.hex()
            rr = db.scalar(
                select(RecoveryRequest)
                .where(RecoveryRequest.operation_id == row.id)
                .with_for_update()
            )
            if rr is None:
                raise ApiError(403, ErrorCode.FORBIDDEN, "Owner request required.")
            rr.status = "ISSUED"
        row.expires_at = expires
        data = data | {
            "ticket_hex": ticket.hex(),
            "request_hex": body.request_hex.lower(),
            "generation": generation,
        }
        row.payload = seal(settings, "operation", row.id, data)
    result = sign_ticket(settings, ticket)
    if secure:
        result["ciphertext_hex"] = data["ciphertext_hex"]
    db.commit()
    return result


@router.post("/pin-resets/{operation_id}/complete")
def complete_reset(
    db: Database,
    identity: Authenticated,
    request: Request,
    operation_id: str,
    body: CardProof,
) -> dict[str, Any]:
    settings = request.app.state.settings
    row, data = operation(db, settings, identity, operation_id, "PIN_RESET", allow_completed=True)
    card = allowed(db, row.card_id)
    if data["key_version"] != card.key_version or not data.get("ticket_hex"):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery ticket unavailable.")
    proof = bytes.fromhex(body.proof_hex)
    if len(proof) != 5 + proof[4] or not 8 <= proof[4] <= 80:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Malformed card recovery proof.")
    generation = int.from_bytes(proof[:4], "big")
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        proof[5:].hex(),
        PROOF + bytes.fromhex(data["ticket_hex"]) + proof[:4],
    )
    native = state(db, card.id, lock=True)
    if generation != data["generation"] + 1:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Unexpected recovery generation.")
    if row.consumed_at is None:
        # A valid signed receipt reconciles a completed card operation after network loss,
        # even if the short operation window has since elapsed.
        if native.pin_generation not in (data["generation"], generation):
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Card generation changed.")
        invalidate_card(db, card.id)
        native.pin_generation = generation
        finish_custody(db, settings, card.id, row.id)
        rr = db.scalar(
            select(RecoveryRequest).where(RecoveryRequest.operation_id == row.id).with_for_update()
        )
        if rr is not None:
            rr.status = "COMPLETED"
            rr.version += 1
            if identity.user.card_activation_required:
                notify(
                    db,
                    card.owner_id,
                    "Thẻ đã kích hoạt",
                    "Bạn đã tự đặt PIN riêng qua khôi phục.",
                    "/my-card",
                )
                notify_admins(
                    db, "Thẻ đã kích hoạt", "Chủ thẻ đã tự đặt PIN riêng.", "/admin/cards"
                )
            identity.user.card_activation_required = False
            notify(
                db,
                card.owner_id,
                "Đã khôi phục PIN",
                "PIN mới đã được thiết lập trên thẻ.",
                "/my-card/pin",
            )
            notify_admins(
                db, "Khôi phục PIN hoàn tất", "Chủ thẻ đã tự thiết lập PIN mới.", "/admin/cards"
            )
        card.pin_changed_at = now()
        card.pin_expires_at = now() + card.pin_validity_days * 86400
        card.version += 1
        row.consumed_at = now()
        audit(
            db,
            request,
            identity.user.id,
            "card.pin_reset_completed",
            "card",
            card.id,
            payload={
                "operation_id": row.id,
                "reason": data["reason"],
                "pin_generation": generation,
            },
        )
    elif native.pin_generation != generation:
        raise ApiError(409, ErrorCode.INVALID_STATE, "A newer PIN change superseded this recovery.")
    db.commit()
    return {
        "card_id": card.id,
        "pin_generation": generation,
        "pin_expires_at": card.pin_expires_at,
        "reset": True,
    }


@router.get("/pin-resets/{operation_id}/replay-ticket")
def replay_ticket(
    db: Database, identity: Authenticated, request: Request, operation_id: str
) -> dict[str, Any]:
    row, data = operation(
        db, request.app.state.settings, identity, operation_id, "PIN_RESET", allow_completed=True
    )
    card = allowed(db, row.card_id)
    if data["key_version"] != card.key_version or not data.get("ticket_hex"):
        return {"available": False}
    return {
        "available": True,
        "card_id": card.id,
        **sign_ticket(request.app.state.settings, bytes.fromhex(data["ticket_hex"])),
    }
