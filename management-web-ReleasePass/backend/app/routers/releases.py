from collections.abc import Callable
from time import time
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import ColumnElement, func, or_, select

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.approvals import Approval
from app.models.cards import Card, CardKey, CardStatus
from app.models.inventory import Artifact
from app.models.release_controls import GroupStatus
from app.models.releases import Deployment, DeploymentStatus, ReleaseAction, ReleaseRequest
from app.models.releases import RequestStatus as Status
from app.routers.accounts import project_or_404
from app.routers.inventory import Key, body_hash, check_version, json_response
from app.schemas.releases import (
    CardWarningCounts,
    DeploymentWorkCounts,
    Draft,
    DraftUpdate,
    DraftUpdateV2,
    DraftV2,
    ProjectWorkSummary,
    Reject,
    ReleasePage,
    ReleaseView,
    Revision,
    RollbackDraft,
    RollbackDraftV2,
    SignedSubmission,
    SubmissionChallengeView,
    SubmissionPrepare,
    SubmissionTicketView,
)
from app.security.policy import (
    Action,
    has_capability,
    hidden_resource,
    require_approver,
    require_assigned_approver,
    require_capability,
    require_project_read,
    require_request_owner,
)
from app.security.tokens import Authenticated, Database
from app.services import developer_submissions
from app.services.accounts import audit
from app.services.approvals import invalidate_round
from app.services.cards import DAY, KEY_WARNING_DAYS, PIN_WARNING_DAYS
from app.services.deployment_state import current_deployment
from app.services.release_controls import (
    active_group,
    group_view,
    release_view,
    require_group_open,
    require_unfrozen,
    snapshot_group,
    validate_quorum_size,
)
from app.services.requests import (
    record_event,
    require_artifact_available,
    require_status,
    rollback_base,
    validate_draft,
)

router = APIRouter()


def get_release(db: Database, user: User, request_id: str) -> ReleaseRequest:
    row = db.get(ReleaseRequest, request_id)
    if row is None:
        raise hidden_resource(user, "Release request not found.")
    require_project_read(db, user, row.project_id)
    return row


def new_release(
    db: Database,
    request: Request,
    user: User,
    draft: Draft | DraftV2,
    action: ReleaseAction,
    target_id: str | None = None,
    base_id: str | None = None,
) -> Response:
    row = ReleaseRequest(
        **draft.model_dump(exclude={"approver_id"}),
        approver_id=draft.approver_id if isinstance(draft, Draft) else draft.approver_ids[0],
        requester_id=user.id,
        action=action,
        status=Status.DRAFT,
        revision=1,
        target_deployment_id=target_id,
        base_deployment_id=base_id,
        created_at=int(time()),
        updated_at=int(time()),
    )
    db.add(row)
    db.flush()
    record_event(db, request, row, user, "create", Status.DRAFT)
    return json_response(release_view(db, row))


@router.get("/release-requests")
def list_releases(db: Database, identity: Authenticated, project_id: str) -> list[ReleaseView]:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    rows = db.scalars(
        select(ReleaseRequest)
        .where(
            ReleaseRequest.project_id == project_id,
        )
        .order_by(ReleaseRequest.created_at.desc(), ReleaseRequest.id)
    )
    return [release_view(db, row) for row in rows]


@router.get("/v2/release-requests")
def list_releases_v2(
    db: Database,
    identity: Authenticated,
    project_id: str,
    status: Annotated[list[Status] | None, Query()] = None,
    assigned_to_me: bool = False,
    mine: bool = False,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReleasePage:
    user = identity.user
    require_project_read(db, user, project_id)
    project_or_404(db, project_id)
    statement = select(ReleaseRequest).where(ReleaseRequest.project_id == project_id)
    if status:
        statement = statement.where(ReleaseRequest.status.in_(status))
    if assigned_to_me:
        statement = statement.where(assigned_to(user.id))
    if mine:
        statement = statement.where(ReleaseRequest.requester_id == user.id)
    if q:
        statement = statement.join(Artifact, Artifact.id == ReleaseRequest.artifact_id).where(
            or_(
                Artifact.package_name.icontains(q, autoescape=True),
                Artifact.version_name.icontains(q, autoescape=True),
                Artifact.version_code.icontains(q, autoescape=True),
            )
        )
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    rows = db.scalars(
        statement.order_by(ReleaseRequest.created_at.desc(), ReleaseRequest.id)
        .limit(limit)
        .offset(offset)
    )
    return ReleasePage(items=[release_view(db, row) for row in rows], total=total or 0)


def assigned_to(user_id: str) -> ColumnElement[bool]:
    return or_(
        ReleaseRequest.approver_ids.contains([user_id]),
        ReleaseRequest.approver_ids.is_(None) & (ReleaseRequest.approver_id == user_id),
    )


@router.get("/projects/{project_id}/work-summary")
def project_work_summary(
    db: Database,
    identity: Authenticated,
    project_id: str,
) -> ProjectWorkSummary:
    user = identity.user
    require_project_read(db, user, project_id)
    project_or_404(db, project_id)
    project_scope = ReleaseRequest.project_id == project_id
    pending = 0
    if has_capability(db, user, project_id, Action.REQUEST_REVIEW):
        already_signed = (
            select(Approval.id)
            .where(
                Approval.request_id == ReleaseRequest.id,
                Approval.revision == ReleaseRequest.revision,
                Approval.approver_id == user.id,
            )
            .exists()
        )
        pending = (
            db.scalar(
                select(func.count())
                .select_from(ReleaseRequest)
                .where(
                    project_scope,
                    assigned_to(user.id),
                    ReleaseRequest.requester_id != user.id,
                    ReleaseRequest.status.in_((Status.PENDING_APPROVAL, Status.PARTIALLY_APPROVED)),
                    ReleaseRequest.approval_round_invalidated.is_(False),
                    ~already_signed,
                )
            )
            or 0
        )
    own_status_counts = {
        status: count
        for status, count in db.execute(
            select(ReleaseRequest.status, func.count())
            .where(project_scope, ReleaseRequest.requester_id == user.id)
            .group_by(ReleaseRequest.status)
        )
    }
    jobs = {
        status: count
        for status, count in db.execute(
            select(Deployment.status, func.count())
            .join(ReleaseRequest, ReleaseRequest.id == Deployment.request_id)
            .where(
                project_scope,
                Deployment.status.in_((DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN)),
            )
            .group_by(Deployment.status)
        )
    }
    now = int(time())
    key_warnings, pin_warnings = db.execute(
        select(
            func.count().filter(CardKey.expires_at <= now + KEY_WARNING_DAYS * DAY),
            func.count().filter(Card.pin_expires_at <= now + PIN_WARNING_DAYS * DAY),
        )
        .select_from(Card)
        .join(CardKey, (CardKey.card_id == Card.id) & (CardKey.key_version == Card.key_version))
        .where(Card.owner_id == user.id, Card.status == CardStatus.ACTIVE)
    ).one()
    return ProjectWorkSummary(
        assigned_to_me_pending=pending,
        my_requests_by_status={status: own_status_counts.get(status, 0) for status in Status},
        deployments=DeploymentWorkCounts(
            started=jobs.get(DeploymentStatus.STARTED, 0),
            unknown=jobs.get(DeploymentStatus.UNKNOWN, 0),
        ),
        card_warnings=CardWarningCounts(key=key_warnings, pin=pin_warnings),
    )


@router.get("/release-requests/{request_id}")
def release_details(db: Database, identity: Authenticated, request_id: str) -> ReleaseView:
    return release_view(db, get_release(db, identity.user, request_id))


@router.post("/release-requests", response_model=ReleaseView)
def create_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    body: Draft,
) -> Response:
    return create_release_draft(db, identity.user, key, request, body)


@router.post("/v2/release-requests", response_model=ReleaseView)
def create_release_v2(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    body: DraftV2,
) -> Response:
    return create_release_draft(db, identity.user, key, request, body)


def create_release_draft(
    db: Database,
    user: User,
    key: Key,
    request: Request,
    body: Draft | DraftV2,
) -> Response:
    require_capability(db, user, body.project_id, Action.REQUEST_MANAGE_OWN)

    def operation() -> Response:
        project_or_404(db, body.project_id, lock=True)
        require_capability(db, user, body.project_id, Action.REQUEST_MANAGE_OWN)
        validate_draft(db, body, user.id)
        return new_release(db, request, user, body, ReleaseAction.RELEASE)

    return key.execute(f"user:{user.id}", body_hash(body), operation)


@router.post("/rollback-requests", response_model=ReleaseView)
def create_rollback(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    body: RollbackDraft,
) -> Response:
    return create_rollback_draft(db, identity.user, key, request, body)


@router.post("/v2/rollback-requests", response_model=ReleaseView)
def create_rollback_v2(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    body: RollbackDraftV2,
) -> Response:
    return create_rollback_draft(db, identity.user, key, request, body)


def create_rollback_draft(
    db: Database,
    user: User,
    key: Key,
    request: Request,
    body: RollbackDraft | RollbackDraftV2,
) -> Response:
    target = db.get(Deployment, body.target_deployment_id)
    if target is None:
        raise hidden_resource(user, "Deployment not found.")
    original = get_release(db, user, target.request_id)
    require_capability(db, user, original.project_id, Action.REQUEST_MANAGE_OWN)

    def operation() -> Response:
        project_or_404(db, original.project_id, lock=True)
        require_capability(db, user, original.project_id, Action.REQUEST_MANAGE_OWN)
        db.refresh(target)
        db.refresh(original)
        base = rollback_base(db, target, original.project_id, original.device_id)
        fields = {
            "project_id": original.project_id,
            "artifact_id": original.artifact_id,
            "environment_id": original.environment_id,
            "device_id": original.device_id,
            "reason": body.reason,
        }
        draft: Draft | DraftV2
        if isinstance(body, RollbackDraftV2):
            draft = DraftV2(**fields, approver_ids=body.approver_ids)
        else:
            draft = Draft(**fields, approver_id=body.approver_id)
        validate_draft(db, draft, user.id)
        return new_release(db, request, user, draft, ReleaseAction.ROLLBACK, target.id, base.id)

    return key.execute(f"user:{user.id}", body_hash(body), operation)


def mutate(
    db: Database,
    key: Key,
    request: Request,
    user: User,
    request_id: str,
    body: Revision,
    action: str,
    status: Status,
    allowed: tuple[Status, ...],
    change: Callable[[ReleaseRequest], None] | None = None,
    reason: str | None = None,
    session_id: str | None = None,
) -> Response:
    release = get_release(db, user, request_id)

    def check_permission(row: ReleaseRequest) -> None:
        if action == "reject":
            require_assigned_approver(db, row, user)
        else:
            require_request_owner(db, user, row)

    check_permission(release)

    def operation() -> Response:
        project_or_404(db, release.project_id, lock=True)
        db.refresh(release, with_for_update=True)
        db.refresh(user, with_for_update=True)
        check_permission(release)
        if action in {"submit", "resubmit"}:
            require_unfrozen(db, release.project_id)
        check_version(release.revision, body.revision)
        require_status(release, *allowed)
        if action == "reject":
            require_group_open(db, release)
        if change is not None:
            change(release)
        if action in {"update", "resubmit", "reject", "withdraw"}:
            group = active_group(db, release, lock=True)
            invalidated = release.approval_round_invalidated or (
                group is not None
                and group_view(db, group, release).status == GroupStatus.INVALIDATED
            )
            if action == "resubmit" and release.status != Status.APPROVED and not invalidated:
                raise ApiError(409, ErrorCode.INVALID_STATE, "Approval round is still open.")
            invalidate_round(
                db, release, require_ineffective=action == "resubmit" and not invalidated
            )
            if group is not None and group.status != GroupStatus.CONSUMED:
                group.status = GroupStatus.INVALIDATED
        if action in {"update", "resubmit"}:
            release.revision += 1
        if action in {"submit", "resubmit"}:
            release.approval_round_invalidated = False
            if release.action == ReleaseAction.RELEASE and release.approver_ids is not None:
                current = current_deployment(db, release.device_id)
                release.base_deployment_id = current.id if current else None
            snapshot_group(db, release)
        record_event(db, request, release, user, action, status, reason)
        return json_response(release_view(db, release))

    actor = f"user:{user.id}" + (f":session:{session_id}" if session_id else "")
    return key.execute(actor, body_hash(body), operation)


@router.put("/release-requests/{request_id}", response_model=ReleaseView)
def update_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: DraftUpdate,
) -> Response:
    return update_release_draft(db, identity.user, key, request, request_id, body)


@router.put("/v2/release-requests/{request_id}", response_model=ReleaseView)
def update_release_v2(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: DraftUpdateV2,
) -> Response:
    return update_release_draft(db, identity.user, key, request, request_id, body)


def update_release_draft(
    db: Database,
    user: User,
    key: Key,
    request: Request,
    request_id: str,
    body: DraftUpdate | DraftUpdateV2,
) -> Response:
    def change(row: ReleaseRequest) -> None:
        if body.project_id != row.project_id:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Request project cannot change.")
        if row.action == ReleaseAction.ROLLBACK and (
            body.artifact_id,
            body.environment_id,
            body.device_id,
        ) != (row.artifact_id, row.environment_id, row.device_id):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Rollback destination cannot change.")
        validate_draft(db, body, user.id)
        row.artifact_id = body.artifact_id
        row.environment_id = body.environment_id
        row.device_id = body.device_id
        row.approver_ids = body.approver_ids if isinstance(body, DraftUpdateV2) else None
        row.approver_id = (
            body.approver_ids[0] if isinstance(body, DraftUpdateV2) else body.approver_id
        )
        row.reason = body.reason

    return mutate(
        db,
        key,
        request,
        user,
        request_id,
        body,
        "update",
        Status.DRAFT,
        (Status.DRAFT,),
        change,
    )


def validate_submission(db: Database, row: ReleaseRequest) -> None:
    require_artifact_available(db.get_one(Artifact, row.artifact_id))
    approvers = row.approver_ids or ([row.approver_id] if row.approver_id is not None else [])
    validate_quorum_size(db, row.project_id, row.environment_id, approvers)
    for approver_id in approvers:
        require_approver(db, row.requester_id, approver_id, row.project_id)
    if row.action == ReleaseAction.ROLLBACK:
        target = db.get(Deployment, row.target_deployment_id) if row.target_deployment_id else None
        if target is None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Rollback target no longer exists.")
        rollback_base(db, target, row.project_id, row.device_id, row.base_deployment_id)
    else:
        from app.services.comparison import comparison_for, require_version_increased

        require_version_increased(comparison_for(db, row))


@router.post(
    "/release-requests/{request_id}/submission-challenges",
    response_model=SubmissionChallengeView,
)
def prepare_submission(
    db: Database, identity: Authenticated, key: Key, request: Request,
    request_id: str, body: SubmissionPrepare,
) -> Response:
    release = get_release(db, identity.user, request_id)
    require_request_owner(db, identity.user, release)

    def operation() -> Response:
        project_or_404(db, release.project_id, lock=True)
        db.refresh(release, with_for_update=True)
        db.refresh(identity.user, with_for_update=True)
        require_request_owner(db, identity.user, release)
        require_unfrozen(db, release.project_id)
        check_version(release.revision, body.revision)
        require_status(release, *((Status.DRAFT,) if body.action == "submit" else (
            Status.APPROVED, Status.PENDING_APPROVAL, Status.PARTIALLY_APPROVED,
        )))
        validate_submission(db, release)
        result = developer_submissions.prepare(
            db, request.app.state.settings, identity, release, body,
        )
        audit(db, request, identity.user.id, "release_request.confirmation.prepare",
              "release_request", release.id, project_id=release.project_id)
        return json_response(SubmissionChallengeView.model_validate(result))

    return key.execute(
        f"user:{identity.user.id}:session:{identity.session.id}", body_hash(body), operation,
    )


@router.get("/submission-challenges/{operation_id}", response_model=SubmissionTicketView)
@router.get("/oracle/submission-challenges/{operation_id}", include_in_schema=False)
def submission_ticket(
    db: Database, identity: Authenticated, request: Request, operation_id: str,
) -> dict[str, Any]:
    return developer_submissions.ticket(db, request.app.state.settings, identity, operation_id)


def validate_signed_submission(
    db: Database, request: Request, identity: Authenticated, row: ReleaseRequest,
    body: SignedSubmission, action: str,
) -> None:
    validate_submission(db, row)
    developer_submissions.confirm(db, request.app.state.settings, identity, row, body, action)
    audit(db, request, identity.user.id, "release_request.developer.confirmed",
          "release_request", row.id, project_id=row.project_id,
          payload={"confirmation_id": str(body.confirmation_id), "revision": body.revision})


@router.post("/release-requests/{request_id}/submit", response_model=ReleaseView)
def submit_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: SignedSubmission,
) -> Response:
    return mutate(
        db,
        key,
        request,
        identity.user,
        request_id,
        body,
        "submit",
        Status.PENDING_APPROVAL,
        (Status.DRAFT,),
        lambda row: validate_signed_submission(db, request, identity, row, body, "submit"),
        session_id=identity.session.id,
    )


@router.post("/release-requests/{request_id}/withdraw", response_model=ReleaseView)
def withdraw_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: Revision,
) -> Response:
    return mutate(
        db,
        key,
        request,
        identity.user,
        request_id,
        body,
        "withdraw",
        Status.WITHDRAWN,
        (Status.DRAFT, Status.PENDING_APPROVAL, Status.PARTIALLY_APPROVED),
    )


@router.post("/release-requests/{request_id}/reject", response_model=ReleaseView)
def reject_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: Reject,
) -> Response:
    return mutate(
        db,
        key,
        request,
        identity.user,
        request_id,
        body,
        "reject",
        Status.REJECTED,
        (Status.PENDING_APPROVAL, Status.PARTIALLY_APPROVED),
        reason=body.reason,
    )


@router.post("/release-requests/{request_id}/resubmit", response_model=ReleaseView)
def resubmit_release(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    request_id: str,
    body: SignedSubmission,
) -> Response:
    return mutate(
        db,
        key,
        request,
        identity.user,
        request_id,
        body,
        "resubmit",
        Status.PENDING_APPROVAL,
        (Status.APPROVED, Status.PENDING_APPROVAL, Status.PARTIALLY_APPROVED),
        lambda row: validate_signed_submission(db, request, identity, row, body, "resubmit"),
        session_id=identity.session.id,
    )
