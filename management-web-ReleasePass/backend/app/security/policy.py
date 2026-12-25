from collections.abc import Iterable
from enum import StrEnum

from sqlalchemy import ColumnElement, select, true
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.accounts import Membership, Project, Role, User
from app.models.approvals import Approval, Challenge
from app.models.cards import Card, Enrollment
from app.models.inventory import Artifact, Device, Runner
from app.models.quota import QuotaGrant
from app.models.releases import Deployment, ReleaseRequest


class Action(StrEnum):
    PROJECT_READ = "project.read"
    DIAGNOSTICS_READ = "diagnostics.read"
    DIAGNOSTICS_CREATE = "diagnostics.create"
    ARTIFACT_UPLOAD = "artifact.upload"
    ARTIFACT_ARCHIVE_OWN = "artifact.archive_own"
    REQUEST_MANAGE_OWN = "request.manage_own"
    REQUEST_REVIEW = "request.review"
    DEPLOYMENT_PREPARE = "deployment.prepare"
    DEPLOYMENT_RUN_OWN = "deployment.run_own"
    HISTORY_EXPORT = "history.export"
    ADMIN_USERS = "admin.users"
    ADMIN_PROJECTS = "admin.projects"
    ADMIN_ENVIRONMENTS = "admin.environments"
    ADMIN_CARDS = "admin.cards"
    ADMIN_QUOTA = "admin.quota"
    ADMIN_RELEASE_CONTROL = "admin.release_control"
    ADMIN_AUDIT = "admin.audit"
    ADMIN_EMERGENCY_REVOKE = "admin.emergency_revoke"
    ADMIN_MARK_UNKNOWN = "admin.mark_unknown"


SYSTEM_ACTIONS = tuple(
    action
    for action in Action
    if action.value.startswith("admin.") and action != Action.ADMIN_QUOTA
)
READ_ACTIONS = {Action.PROJECT_READ, Action.HISTORY_EXPORT, Action.DIAGNOSTICS_READ}
ROLE_ACTIONS = {
    Role.DEVELOPER: {
        Action.ARTIFACT_UPLOAD,
        Action.ARTIFACT_ARCHIVE_OWN,
        Action.REQUEST_MANAGE_OWN,
        Action.DIAGNOSTICS_CREATE,
    },
    Role.APPROVER: {
        Action.REQUEST_REVIEW, Action.DEPLOYMENT_PREPARE, Action.DEPLOYMENT_RUN_OWN,
        Action.DIAGNOSTICS_CREATE,
    },
}


def system_capabilities(user: User) -> list[Action]:
    return list(SYSTEM_ACTIONS) if user.active and user.is_admin else []


def project_capabilities(user: User, roles: Iterable[Role]) -> list[Action]:
    if not user.active:
        return []
    granted = set(READ_ACTIONS) if user.is_admin else set()
    for role in roles:
        granted.update(READ_ACTIONS)
        granted.update(ROLE_ACTIONS[role])
    return [action for action in Action if action in granted]


def project_access(user: User) -> ColumnElement[bool]:
    if Action.ADMIN_PROJECTS in system_capabilities(user):
        return true()
    return Project.id.in_(select(Membership.project_id).where(Membership.user_id == user.id))


def card_access(user: User) -> ColumnElement[bool]:
    if Action.ADMIN_CARDS in system_capabilities(user):
        return true()
    return Card.owner_id == user.id


def require_system_capability(user: User, action: Action) -> None:
    if action not in system_capabilities(user):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Administrator access required.")


def has_capability(db: Session, user: User, project_id: str, action: Action) -> bool:
    if action in project_capabilities(user, ()):
        return True
    roles = db.scalars(
        select(Membership.role).where(
            Membership.project_id == project_id, Membership.user_id == user.id
        )
    )
    return action in project_capabilities(user, roles)


def require_capability(db: Session, user: User, project_id: str, action: Action) -> None:
    if not has_capability(db, user, project_id, action):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Project access required.")


def require_project_read(db: Session, user: User, project_id: str) -> None:
    require_capability(db, user, project_id, Action.PROJECT_READ)


def hidden_resource(
    user: User, message: str, *, status: int = 404, code: ErrorCode = ErrorCode.NOT_FOUND
) -> ApiError:
    if not system_capabilities(user):
        return ApiError(403, ErrorCode.FORBIDDEN, "Resource access required.")
    return ApiError(status, code, message)


def require_not_requester(user: User, release: ReleaseRequest, code: ErrorCode) -> None:
    if user.id == release.requester_id:
        message = (
            "Requester cannot approve."
            if code == ErrorCode.SELF_APPROVAL_FORBIDDEN
            else "Requester cannot deploy their own request."
        )
        raise ApiError(403, code, message)


def require_request_owner(db: Session, user: User, release: ReleaseRequest) -> None:
    if user.id != release.requester_id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Requester access required.")
    require_capability(db, user, release.project_id, Action.REQUEST_MANAGE_OWN)


def require_approver(
    db: Session, requester_id: str, approver_id: str | None, project_id: str
) -> None:
    if requester_id == approver_id:
        raise ApiError(403, ErrorCode.SELF_APPROVAL_FORBIDDEN, "Requester cannot approve.")
    approver = db.get(User, approver_id) if approver_id is not None else None
    if approver is None or not has_capability(db, approver, project_id, Action.REQUEST_REVIEW):
        raise ApiError(
            403, ErrorCode.APPROVER_MISMATCH, "Approver must be an active project approver."
        )


def require_assigned_approver(db: Session, release: ReleaseRequest, user: User) -> None:
    require_not_requester(user, release, ErrorCode.SELF_APPROVAL_FORBIDDEN)
    assigned: Iterable[str | None] = release.approver_ids or (release.approver_id,)
    if user.id not in assigned:
        raise ApiError(403, ErrorCode.APPROVER_MISMATCH, "User is not assigned to this request.")
    require_approver(db, release.requester_id, user.id, release.project_id)


def require_prepare(db: Session, user: User, release: ReleaseRequest) -> None:
    require_capability(db, user, release.project_id, Action.DEPLOYMENT_PREPARE)
    require_not_requester(user, release, ErrorCode.SELF_DEPLOY_FORBIDDEN)


def require_preparer(db: Session, user: User, job: Deployment, release: ReleaseRequest) -> None:
    if job.prepared_by != user.id:
        raise ApiError(403, ErrorCode.PREPARER_MISMATCH, "User did not prepare this deployment.")
    require_capability(db, user, release.project_id, Action.DEPLOYMENT_RUN_OWN)
    require_not_requester(user, release, ErrorCode.SELF_DEPLOY_FORBIDDEN)


def is_approver(db: Session, user: User) -> bool:
    return user.active and (
        db.scalar(
            select(Membership.user_id)
            .where(Membership.user_id == user.id, Membership.role == Role.APPROVER)
            .limit(1)
        )
        is not None
    )


def require_card_access(user: User, card: Card, *, owner_only: bool = False) -> None:
    if user.id != card.owner_id and (
        owner_only or Action.ADMIN_CARDS not in system_capabilities(user)
    ):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Card access required.")


def require_approver_card(db: Session, user: User, card: Card) -> None:
    require_card_access(user, card, owner_only=True)
    if not is_approver(db, user):
        raise ApiError(403, ErrorCode.FORBIDDEN, "An active approver must own this card.")


def is_cardholder(db: Session, user: User) -> bool:
    """Personal card access never grants approval or deployment capabilities."""
    return (
        user.active
        and db.scalar(
            select(Membership.user_id)
            .where(
                Membership.user_id == user.id,
                Membership.role.in_((Role.DEVELOPER, Role.APPROVER)),
            )
            .limit(1)
        )
        is not None
    )


def require_cardholder(db: Session, user: User, card: Card) -> None:
    require_card_access(user, card, owner_only=True)
    if not is_cardholder(db, user):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Active cardholder membership required.")


def require_grant_claim(
    db: Session, user: User, grant: QuotaGrant, card: Card, presented_card_id: str
) -> None:
    require_approver_card(db, user, card)
    if presented_card_id != grant.card_id or grant.owner_id != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Claim requires the grant's owner and card.")


def require_enrollment_admin(user: User, enrollment: Enrollment) -> None:
    if enrollment.admin_id != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Enrollment belongs to a different administrator.")


def require_challenge_session(challenge: Challenge, session_id: str) -> None:
    if challenge.session_id != session_id:
        raise ApiError(
            403, ErrorCode.CHALLENGE_SESSION_MISMATCH, "Challenge uses a different session."
        )


def require_approval_owner(approval: Approval, user: User, card: Card) -> None:
    if approval.card_id != card.id or approval.approver_id != user.id:
        raise ApiError(403, ErrorCode.APPROVER_MISMATCH, "Use the card that issued the approval.")


def require_job_runner(job: Deployment, runner: Runner) -> None:
    if job.runner_id != runner.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Deployment belongs to another runner.")


def require_runner_binding(device: Device, runner_id: str) -> None:
    if device.runner_id != runner_id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Runner is not bound to the device.")


def require_account_state_change(admin: User, user_id: str, active: bool) -> None:
    if user_id == admin.id and not active:
        raise ApiError(409, ErrorCode.INVALID_STATE, "You cannot disable your own account.")


def require_artifact_archive(db: Session, user: User, artifact: Artifact) -> None:
    if Action.ADMIN_PROJECTS in system_capabilities(user):
        return
    if artifact.uploaded_by != user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Artifact uploader access required.")
    require_capability(db, user, artifact.project_id, Action.ARTIFACT_ARCHIVE_OWN)
