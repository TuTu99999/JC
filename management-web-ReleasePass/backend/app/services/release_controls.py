from hashlib import sha256
from time import time

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.accounts import Project
from app.models.approvals import Approval, ApprovalStatus, Challenge, Decision
from app.models.release_controls import ApprovalGroup, ApprovalPolicy, GroupStatus, ReleaseControl
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest, RequestStatus
from app.schemas.release_controls import ApprovalGroupView, GroupMember
from app.schemas.releases import ReleaseView
from app.security.card_signatures import canonical_bytes
from app.services.approvals import effective_reasons


def required_count(db: Session, project_id: str, environment_id: str) -> int:
    policy = db.get(ApprovalPolicy, (project_id, environment_id))
    return policy.required_approvals if policy else 1


def require_unfrozen(db: Session, project_id: str) -> None:
    control = db.get(ReleaseControl, project_id)
    if control is not None and control.frozen:
        raise ApiError(409, ErrorCode.PROJECT_FROZEN, "Project release activity is frozen.")


def validate_quorum_size(
    db: Session,
    project_id: str,
    environment_id: str,
    approvers: list[str],
) -> None:
    count = required_count(db, project_id, environment_id)
    if len(approvers) != count or len(set(approvers)) != count:
        raise ApiError(409, ErrorCode.QUORUM_NOT_MET, f"Select {count} distinct approver(s).")


def active_group(
    db: Session, release: ReleaseRequest, *, lock: bool = False
) -> ApprovalGroup | None:
    query = select(ApprovalGroup).where(
        ApprovalGroup.request_id == release.id,
        ApprovalGroup.revision == release.revision,
    )
    if lock:
        query = query.with_for_update()
    return db.scalar(query)


def snapshot_group(db: Session, release: ReleaseRequest) -> None:
    if release.approver_ids is None:
        return
    project = db.get_one(Project, release.project_id)
    group = ApprovalGroup(
        request_id=release.id,
        revision=release.revision,
        required_count=len(release.approver_ids),
        policy_version=project.approval_policy_version,
        approver_ids=release.approver_ids,
        policy_hash=sha256(
            canonical_bytes(
                {
                    "project_id": release.project_id,
                    "environment_id": release.environment_id,
                    "policy_version": project.approval_policy_version,
                    "revision": release.revision,
                    "approver_ids": sorted(release.approver_ids),
                    "required_count": len(release.approver_ids),
                }
            )
        ).hexdigest(),
        status=GroupStatus.PENDING,
    )
    db.add(group)
    db.flush()


def group_approvals(db: Session, group: ApprovalGroup, *, lock: bool = False) -> list[Approval]:
    query = select(Approval).where(Approval.group_id == group.id).order_by(Approval.id)
    if lock:
        query = query.with_for_update()
    return list(db.scalars(query))


def group_view(db: Session, group: ApprovalGroup, release: ReleaseRequest) -> ApprovalGroupView:
    approvals = group_approvals(db, group)
    approved = {row.approver_id: row for row in approvals}
    reasons = []
    if group.status in (GroupStatus.CONSUMED, GroupStatus.INVALIDATED):
        reasons.append(group.status.value)
    if group.revision != release.revision or release.approval_round_invalidated:
        reasons.append("REVISION_INVALIDATED")
    valid = [
        row
        for row in approvals
        if not effective_reasons(db, row, release)
        and row.revision == group.revision
        and row.descriptor.get("approval_group_id") == group.id
        and row.descriptor.get("policy_hash") == group.policy_hash
        and row.approver_id in group.approver_ids
    ]
    if len(valid) != len(approvals):
        reasons.append("MEMBER_INEFFECTIVE")
    if len({row.card_id for row in valid}) != group.required_count:
        reasons.append("QUORUM_NOT_MET")
    invalidated = group.status != GroupStatus.CONSUMED and any(
        reason != "QUORUM_NOT_MET" for reason in reasons
    )
    return ApprovalGroupView(
        id=group.id,
        request_id=release.id,
        revision=group.revision,
        required_count=group.required_count,
        signed_count=len(valid),
        policy_hash=group.policy_hash,
        status=GroupStatus.INVALIDATED if invalidated else group.status,
        members=[
            GroupMember(
                approver_id=user_id,
                approval_id=approved[user_id].id if user_id in approved else None,
                expires_at=approved[user_id].expires_at if user_id in approved else None,
            )
            for user_id in group.approver_ids
        ],
        effective=not reasons and group.status == GroupStatus.APPROVED,
        effective_reasons=reasons,
    )


def release_view(db: Session, release: ReleaseRequest) -> ReleaseView:
    view = ReleaseView.model_validate(release)
    from app.models.submissions import DeveloperSubmission
    from app.schemas.releases import DeveloperConfirmationView

    confirmation = db.scalar(select(DeveloperSubmission).where(
        DeveloperSubmission.request_id == release.id,
        DeveloperSubmission.revision == release.revision,
    ))
    if confirmation is not None:
        view.developer_confirmation = DeveloperConfirmationView.model_validate(confirmation)
    group = active_group(db, release) if release.approver_ids is not None else None
    if group is not None:
        view.approval_group_id = group.id
        view.approval_group = group_view(db, group, release)
        view.policy_version = group.policy_version
        view.approval_round_invalidated = view.approval_group.status == GroupStatus.INVALIDATED
        view.signed_approver_ids = (
            [
                row.approver_id
                for row in group_approvals(db, group)
                if not effective_reasons(db, row, release)
            ]
            if not view.approval_round_invalidated
            else []
        )
    return view


def require_group_open(db: Session, release: ReleaseRequest) -> ApprovalGroup | None:
    if release.approval_round_invalidated:
        raise ApiError(409, ErrorCode.APPROVAL_GROUP_INVALID, "Approval round was invalidated.")
    group = active_group(db, release, lock=True)
    if group and group_view(db, group, release).status == GroupStatus.INVALIDATED:
        raise ApiError(409, ErrorCode.APPROVAL_GROUP_INVALID, "Approval round was invalidated.")
    if release.approver_ids is not None and group is None:
        raise ApiError(409, ErrorCode.APPROVAL_GROUP_INVALID, "Approval round is missing.")
    return group


def invalidate_project_rounds(db: Session, project_id: str) -> None:
    release_ids = select(ReleaseRequest.id).where(ReleaseRequest.project_id == project_id)
    db.execute(
        update(Challenge)
        .where(
            Challenge.request_id.in_(release_ids),
            Challenge.completed_at.is_(None),
            Challenge.action != Decision.REVOKE_APPROVAL,
        )
        .values(invalidated_at=int(time()))
    )
    db.execute(
        update(ApprovalGroup)
        .where(
            ApprovalGroup.request_id.in_(release_ids),
            ApprovalGroup.status.not_in((GroupStatus.CONSUMED, GroupStatus.INVALIDATED)),
        )
        .values(status=GroupStatus.INVALIDATED)
    )
    db.execute(
        update(Approval)
        .where(
            Approval.request_id.in_(release_ids),
            Approval.status == ApprovalStatus.ISSUED,
        )
        .values(status=ApprovalStatus.INVALIDATED)
    )
    db.execute(
        update(ReleaseRequest)
        .where(
            ReleaseRequest.project_id == project_id,
            ReleaseRequest.status.in_(
                (
                    RequestStatus.PENDING_APPROVAL,
                    RequestStatus.PARTIALLY_APPROVED,
                    RequestStatus.APPROVED,
                )
            ),
            ~ReleaseRequest.id.in_(
                select(Approval.request_id).where(
                    Approval.status == ApprovalStatus.CONSUMED,
                )
            ),
        )
        .values(approval_round_invalidated=True)
    )
    db.execute(
        update(Deployment)
        .where(
            Deployment.request_id.in_(release_ids),
            Deployment.status == DeploymentStatus.PREPARED,
        )
        .values(
            status=DeploymentStatus.CANCELLED,
            reason="Release policy or control changed.",
            finished_at=int(time()),
        )
    )
