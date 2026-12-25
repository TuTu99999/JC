from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.errors import ApiError, ErrorCode
from app.models.cards import Card
from app.models.oracle import OracleCard, OracleOperation
from app.models.recovery import RecoveryRequest, RecoverySecret
from app.routers.inventory import Key
from app.routers.pin_recovery import RecoveryInput, RecoveryView, allowed
from app.schemas.accounts import Input
from app.security.tokens import Authenticated, Database, ManageCards
from app.services.accounts import audit
from app.services.notifications import notify, notify_admins
from app.services.oracle_state import create_operation, now, state

router = APIRouter(prefix="/oracle", tags=["Owner PIN recovery"])
OPEN = ("PENDING", "APPROVED", "ISSUED")


class RequestView(BaseModel):
    purpose: Literal["PIN_RESET", "PIN_UNLOCK"] = "PIN_RESET"
    can_renew: bool = False
    id: str
    card_id: str
    owner_id: str
    admin_id: str | None
    reason: str
    status: str
    version: int
    created_at: int
    expires_at: int


class RequestPage(BaseModel):
    items: list[RequestView]
    has_more: bool
    active_purpose: Literal["PIN_RESET", "PIN_UNLOCK"] | None = None


class Approval(Input):
    expected_version: Annotated[int, Field(ge=1)]
    approve: bool


class OwnerRecoveryInput(RecoveryInput):
    purpose: Literal["PIN_RESET", "PIN_UNLOCK"] = "PIN_RESET"


def view(row: RecoveryRequest) -> RequestView:
    status = (
        "EXPIRED"
        if row.expires_at <= now() and row.status in ("PENDING", "APPROVED")
        else row.status
    )
    return RequestView(
        purpose=row.purpose,
        can_renew=row.status in OPEN and row.expires_at <= now(),
        id=row.id,
        card_id=row.card_id,
        owner_id=row.owner_id,
        admin_id=row.admin_id,
        reason=row.reason,
        status=status,
        version=row.version,
        created_at=row.created_at,
        expires_at=row.expires_at,
    )


@router.get("/cards/{card_id}/recovery-capability")
def capability(db: Database, identity: Authenticated, card_id: str) -> dict[str, bool]:
    from app.services.cards import get_card

    get_card(db, identity.user, card_id)
    row = db.get(RecoverySecret, card_id)
    native = db.get(OracleCard, card_id)
    return {
        "supported": bool(row and row.provisioned),
        "unlock_supported": bool(native and native.pin_unlock_supported),
    }


@router.get("/pin-recovery-requests", response_model=RequestPage)
def list_requests(
    db: Database,
    identity: Authenticated,
    card_id: str | None = None,
    purpose: Literal["PIN_RESET", "PIN_UNLOCK"] | None = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RequestPage:
    q = select(RecoveryRequest)
    if not identity.user.is_admin:
        q = q.where(RecoveryRequest.owner_id == identity.user.id)
    if card_id:
        q = q.where(RecoveryRequest.card_id == card_id)
    active = db.scalar(
        q.where(
            RecoveryRequest.status.in_(OPEN),
            or_(RecoveryRequest.status == "ISSUED", RecoveryRequest.expires_at > now()),
        ).limit(1)
    )
    if purpose:
        q = q.where(RecoveryRequest.purpose == purpose)
    rows = list(
        db.scalars(
            q.order_by(RecoveryRequest.created_at.desc(), RecoveryRequest.id.desc())
            .offset(offset)
            .limit(11)
        )
    )
    return RequestPage(
        items=[view(row) for row in rows[:10]],
        has_more=len(rows) > 10,
        active_purpose=active.purpose if active else None,
    )


@router.post("/cards/{card_id}/pin-recovery-requests", response_model=RequestView)
def create_request(
    db: Database,
    identity: Authenticated,
    request: Request,
    card_id: str,
    body: OwnerRecoveryInput,
    key: Key,
) -> Response:
    def run() -> Response:
        card = allowed(db, card_id)
        if card.owner_id != identity.user.id:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Only the card owner requests recovery.")
        secret = db.get(RecoverySecret, card.id)
        if body.purpose == "PIN_RESET" and (secret is None or not secret.provisioned):
            raise ApiError(
                409, ErrorCode.INVALID_STATE, "This legacy card has no owner recovery custody."
            )
        if body.purpose == "PIN_UNLOCK" and not state(db, card.id).pin_unlock_supported:
            raise ApiError(
                409,
                ErrorCode.CARD_UPGRADE_REQUIRED,
                "This card has no separate PIN unlock command; its data is unchanged.",
            )
        for existing in db.scalars(
            select(RecoveryRequest)
            .where(RecoveryRequest.card_id == card.id, RecoveryRequest.status.in_(OPEN))
            .with_for_update()
        ):
            if existing.status != "ISSUED" and existing.expires_at <= now():
                existing.status = "EXPIRED"
            else:
                raise ApiError(409, ErrorCode.INVALID_STATE, "An active recovery already exists.")
        daily = (
            db.scalar(
                select(func.count())
                .select_from(RecoveryRequest)
                .where(
                    RecoveryRequest.card_id == card.id,
                    RecoveryRequest.created_at >= (now() // 86400) * 86400,
                    RecoveryRequest.status.in_(("ISSUED", "COMPLETED")),
                )
            )
            or 0
        )
        if daily >= 3:
            raise ApiError(
                429, ErrorCode.INVALID_STATE, "Recovery daily limit reached; card is not revoked."
            )
        db.flush()
        row = RecoveryRequest(
            purpose=body.purpose,
            card_id=card.id,
            owner_id=card.owner_id,
            reason=body.reason,
            status="PENDING",
            version=1,
            created_at=now(),
            expires_at=now() + 86400,
        )
        db.add(row)
        db.flush()
        notify_admins(
            db,
            "Yêu cầu mở khóa thẻ" if body.purpose == "PIN_UNLOCK" else "Yêu cầu quên PIN",
            "Chủ thẻ cần duyệt để mở khóa, giữ PIN cũ."
            if body.purpose == "PIN_UNLOCK"
            else "Chủ thẻ cần duyệt để tự đặt PIN mới.",
            "/admin/cards?tab="
            + ("unlock" if body.purpose == "PIN_UNLOCK" else "recovery")
            + "&card="
            + card.id,
        )
        audit(
            db,
            request,
            identity.user.id,
            "card.owner_unlock_requested"
            if body.purpose == "PIN_UNLOCK"
            else "card.owner_recovery_requested",
            "card",
            card.id,
            payload={"request_id": row.id},
        )
        return Response(view(row).model_dump_json(), media_type="application/json")

    return key.execute(f"user:{identity.user.id}", key.raw_body_hash or b"", run)


@router.post("/pin-recovery-requests/{request_id}/decision", response_model=RequestView)
def decide(
    db: Database, admin: ManageCards, request: Request, request_id: str, body: Approval, key: Key
) -> Response:
    def run() -> Response:
        # Card lock precedes request lock, matching ticket/complete ordering.
        found = db.get(RecoveryRequest, request_id)
        if found is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Recovery not found.")
        allowed(db, found.card_id)
        row = db.get_one(RecoveryRequest, request_id, with_for_update=True)
        db.refresh(row, with_for_update=True)
        if row.owner_id == admin.id:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Another Admin must approve your recovery.")
        if row.version != body.expected_version:
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Recovery changed.")
        renewal = body.approve and row.status in OPEN and row.expires_at <= now()
        if not renewal and (row.status != "PENDING" or row.expires_at <= now()):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Recovery is not pending.")
        row.status = (
            ("ISSUED" if row.status == "ISSUED" else "APPROVED") if body.approve else "REJECTED"
        )
        row.admin_id = admin.id
        row.version += 1
        row.expires_at = now() + 900
        if renewal and row.operation_id:
            op = db.get_one(OracleOperation, row.operation_id, with_for_update=True)
            if op.consumed_at is None:
                op.expires_at = row.expires_at
        notify(
            db,
            row.owner_id,
            ("Mở khóa thẻ " if row.purpose == "PIN_UNLOCK" else "Quên PIN ")
            + ("được duyệt" if body.approve else "bị từ chối"),
            "Mở thẻ của tôi để xem kết quả.",
            "/my-card/unlock" if row.purpose == "PIN_UNLOCK" else "/my-card/forgot-pin",
        )
        audit(
            db,
            request,
            admin.id,
            "card.owner_unlock_decided"
            if row.purpose == "PIN_UNLOCK"
            else "card.owner_recovery_decided",
            "card",
            row.card_id,
            payload={"request_id": row.id, "approved": body.approve},
        )
        return Response(view(row).model_dump_json(), media_type="application/json")

    return key.execute(f"user:{admin.id}", key.raw_body_hash or b"", run)


@router.post("/pin-recovery-requests/{request_id}/open", response_model=RecoveryView)
def open_request(
    db: Database, identity: Authenticated, request: Request, request_id: str, key: Key
) -> Response:
    def run() -> Response:
        found = db.get(RecoveryRequest, request_id)
        if found is None or found.owner_id != identity.user.id:
            raise ApiError(404, ErrorCode.NOT_FOUND, "Recovery not found.")
        allowed(db, found.card_id)
        row = db.get_one(RecoveryRequest, request_id, with_for_update=True)
        db.refresh(row, with_for_update=True)
        if row.status not in ("APPROVED", "ISSUED", "COMPLETED") or (
            row.expires_at <= now() and row.status == "APPROVED"
        ):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Admin approval is required.")
        if row.operation_id is None:
            card = db.get_one(Card, row.card_id)
            op = create_operation(
                db,
                request.app.state.settings,
                identity,
                row.card_id,
                row.purpose,
                b"",
                row.expires_at,
                reason=row.reason,
                key_version=card.key_version,
            )
            db.flush()
            row.operation_id = op.id
        audit(
            db,
            request,
            identity.user.id,
            "card.owner_unlock_opened"
            if row.purpose == "PIN_UNLOCK"
            else "card.owner_recovery_opened",
            "card",
            row.card_id,
            payload={"request_id": row.id},
        )
        return Response(
            RecoveryView(
                purpose=row.purpose,
                id=row.operation_id,
                card_id=row.card_id,
                expires_at=row.expires_at,
                resume_only=row.status in ("ISSUED", "COMPLETED"),
            ).model_dump_json(),
            media_type="application/json",
        )

    return key.execute(f"user:{identity.user.id}", key.raw_body_hash or b"", run)
