"""Authorize owner self-enrollment after a checked legacy-card export."""

from time import time
from typing import Annotated

from fastapi import APIRouter, Request, Response
from pydantic import Field, StringConstraints, field_validator
from sqlalchemy import select

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.cards import CardStatus
from app.models.releases import Deployment, DeploymentStatus
from app.routers.inventory import Key, body_hash, check_version, json_response
from app.schemas.accounts import Input
from app.schemas.cards import CardView
from app.schemas.releases import Reason
from app.security.policy import require_cardholder
from app.security.tokens import Database, ManageCards
from app.services.accounts import audit
from app.services.cards import card_view, get_card
from app.services.notifications import notify

router = APIRouter(tags=["Card replacement"])


class ReplacementInput(Input):
    expected_version: Annotated[int, Field(ge=1)]
    expected_sign_counter: Annotated[str, StringConstraints(pattern=r"^(0|[1-9][0-9]{0,19})$")]
    reason: Reason

    @field_validator("expected_sign_counter")
    @classmethod
    def uint64(cls, value: str) -> str:
        if int(value) >= 2**64:
            raise ValueError("Counter exceeds uint64")
        return value


@router.post("/cards/{card_id}/replacement", response_model=CardView)
def authorize_replacement(
    db: Database,
    admin: ManageCards,
    request: Request,
    card_id: str,
    body: ReplacementInput,
    key: Key,
) -> Response:
    def run() -> Response:
        source = get_card(db, admin, card_id)
        # Enrollment also locks the owner before testing the one-active-card invariant.
        owner = db.get_one(User, source.owner_id, with_for_update=True)
        db.refresh(source, with_for_update=True)
        require_cardholder(db, owner, source)
        if source.status != CardStatus.ACTIVE:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Source card is not active.")
        check_version(source.version, body.expected_version)
        if source.last_sign_counter != body.expected_sign_counter:
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Source counter changed; export again.")
        # Match the migration command's conservative, system-wide deployment guard.
        if db.scalar(
            select(Deployment.id)
            .where(Deployment.status.in_((DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN)))
            .limit(1)
        ):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Reconcile running deployments first.")
        source.status = CardStatus.REVOKED
        source.revoked_at = int(time())
        source.revoked_reason = body.reason
        source.version += 1
        owner.card_activation_required = True
        audit(
            db,
            request,
            admin.id,
            "card.replacement.authorized",
            "card",
            source.id,
            payload=body.model_dump(),
        )
        notify(
            db,
            owner.id,
            "Thay thẻ đã được duyệt",
            "Tự đặt PIN khi tạo thẻ thay thế. Lịch sử thẻ cũ được giữ lại.",
            "/my-card",
        )
        db.flush()
        return json_response(card_view(db, source))

    return key.execute(f"user:{admin.id}", body_hash(body), run)
