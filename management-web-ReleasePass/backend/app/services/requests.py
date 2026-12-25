from time import time

from fastapi import Request
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.inventory import Artifact, Device, Environment
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest, RequestEvent
from app.models.releases import RequestStatus as Status
from app.schemas.releases import Draft, DraftV2
from app.security.policy import require_approver
from app.services.accounts import audit
from app.services.deployment_state import current_deployment
from app.services.release_controls import validate_quorum_size


def validate_draft(db: Session, draft: Draft | DraftV2, requester_id: str) -> None:
    approvers = draft.approver_ids if isinstance(draft, DraftV2) else [draft.approver_id]
    validate_quorum_size(db, draft.project_id, draft.environment_id, approvers)
    for approver in approvers:
        require_approver(db, requester_id, approver, draft.project_id)
    artifact = db.get(Artifact, draft.artifact_id)
    env = db.get(Environment, draft.environment_id)
    device = db.get(Device, draft.device_id)
    if (
        artifact is None
        or artifact.project_id != draft.project_id
        or env is None
        or env.project_id != draft.project_id
        or device is None
        or device.environment_id != env.id
    ):
        raise ApiError(
            422, ErrorCode.VALIDATION_ERROR, "APK and destination must belong to project."
        )
    require_artifact_available(artifact)


def require_artifact_available(artifact: Artifact) -> None:
    if artifact.archived_at is not None:
        raise ApiError(409, ErrorCode.ARTIFACT_ARCHIVED, "Artifact is archived.")


def rollback_base(
    db: Session,
    target: Deployment,
    project_id: str,
    device_id: str,
    base_id: str | None = None,
) -> Deployment:
    original = db.get(ReleaseRequest, target.request_id)
    current = current_deployment(db, device_id)
    if (
        original is None
        or original.project_id != project_id
        or target.device_id != device_id
        or target.status != DeploymentStatus.SUCCEEDED
        or current is None
        or current.id == target.id
        or (base_id is not None and current.id != base_id)
    ):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Rollback target or base is no longer valid.")
    return current


def require_status(release: ReleaseRequest, *allowed: Status) -> None:
    if release.status not in allowed:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Request cannot change in its current state.")


def record_event(
    db: Session,
    request: Request,
    release: ReleaseRequest,
    user: User,
    action: str,
    status: Status,
    reason: str | None = None,
) -> None:
    previous = release.status if action != "create" else None
    now = int(time())
    release.status = status
    release.updated_at = now
    db.add(
        RequestEvent(
            request_id=release.id,
            actor_id=user.id,
            revision=release.revision,
            previous_status=previous,
            status=status,
            reason=reason,
            created_at=now,
        )
    )
    audit(
        db,
        request,
        user.id,
        f"release_request.{action}",
        "release_request",
        release.id,
        release.project_id,
        {"revision": release.revision, "status": status, "reason": reason},
    )
