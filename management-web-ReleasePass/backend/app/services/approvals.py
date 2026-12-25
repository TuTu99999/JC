from time import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.approvals import Approval, ApprovalStatus, Revocation
from app.models.cards import Card, CardKey, CardStatus
from app.models.releases import ReleaseRequest
from app.schemas.approvals import ApprovalView
from app.security.policy import Action, has_capability
from app.services.comparison import comparison_for


def effective_reasons(db: Session, approval: Approval, release: ReleaseRequest) -> list[str]:
    reasons = []
    now = int(time())
    if approval.status != ApprovalStatus.ISSUED:
        reasons.append(approval.status.value)
    if approval.expires_at <= now:
        reasons.append("APPROVAL_EXPIRED")
    if approval.revision != release.revision:
        reasons.append("REVISION_CHANGED")
    comparison = comparison_for(db, release)
    if approval.descriptor.get("comparison_version") != comparison.comparison_version:
        reasons.append("COMPARISON_STALE")
    approver = db.get(User, approval.approver_id)
    if approver is None or not has_capability(
        db, approver, release.project_id, Action.REQUEST_REVIEW
    ):
        reasons.append("APPROVER_INACTIVE_OR_ROLE_REMOVED")
    card = db.get(Card, approval.card_id)
    if card is None or card.status != CardStatus.ACTIVE:
        reasons.append("CARD_REVOKED")
    elif card.pin_expires_at <= now:
        reasons.append("PIN_EXPIRED")
    key = db.get(CardKey, (approval.card_id, approval.key_version))
    if key is None or key.expires_at <= now or (card and card.key_version != approval.key_version):
        reasons.append("KEY_EXPIRED_OR_CHANGED")
    return reasons


def approval_view(db: Session, approval: Approval, release: ReleaseRequest) -> ApprovalView:
    reasons = effective_reasons(db, approval, release)
    view = ApprovalView.model_validate(approval)
    view.effective = not reasons
    view.effective_reasons = reasons
    if approval.status == ApprovalStatus.ISSUED and approval.expires_at <= int(time()):
        view.status = ApprovalStatus.EXPIRED
    return view


def invalidate_round(db: Session, release: ReleaseRequest, *, require_ineffective: bool) -> None:
    approvals = db.scalars(
        select(Approval)
        .where(
            Approval.request_id == release.id,
            Approval.revision == release.revision,
        )
        .order_by(Approval.id)
        .with_for_update()
    ).all()
    if require_ineffective and any(not effective_reasons(db, row, release) for row in approvals):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Current approval is still effective.")
    for row in approvals:
        if row.status == ApprovalStatus.ISSUED:
            row.status = ApprovalStatus.INVALIDATED


def revoke(db: Session, approval: Approval, actor_id: str, reason: str) -> Revocation:
    if approval.status == ApprovalStatus.CONSUMED:
        raise ApiError(409, ErrorCode.APPROVAL_CONSUMED, "Approval has already been consumed.")
    if approval.status not in (ApprovalStatus.ISSUED, ApprovalStatus.INVALIDATED):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Approval cannot be revoked.")
    approval.status = ApprovalStatus.REVOKED
    approval.revoked_by = actor_id
    approval.revoked_reason = reason
    row = Revocation(
        approval_id=approval.id, actor_id=actor_id, reason=reason, created_at=int(time())
    )
    db.add(row)
    db.flush()
    return row
