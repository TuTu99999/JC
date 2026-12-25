from collections.abc import Sequence
from hashlib import file_digest
from time import time
from uuid import uuid4

from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.approvals import Approval, ApprovalStatus
from app.models.cards import Card
from app.models.inventory import Artifact, Runner
from app.models.releases import Deployment, DeploymentStatus, ReleaseAction, ReleaseRequest
from app.schemas.deployments import DeploymentView
from app.security.tokens import auth_invalid
from app.services.approvals import effective_reasons
from app.services.audit import record_audit
from app.services.maintenance import allow_mutation
from app.services.requests import rollback_base


def deployment_view(row: Deployment, settings: Settings) -> DeploymentView:
    result = DeploymentView.model_validate(row)
    if result.status == DeploymentStatus.STARTED and result.started_at is not None:
        if result.started_at + settings.deployment_timeout_seconds <= int(time()):
            result.status = DeploymentStatus.UNKNOWN
            result.reason = "Runner report timed out."
    return result


def require_available(db: Session, device_id: str, exclude_id: str | None = None) -> None:
    query = select(Deployment.id).where(
        Deployment.device_id == device_id,
        Deployment.status.in_((DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN)),
    )
    if exclude_id is not None:
        query = query.where(Deployment.id != exclude_id)
    if db.scalar(query.limit(1)) is not None:
        raise ApiError(409, ErrorCode.DEVICE_BUSY, "Device has an unfinished deployment.")


def validate_runner(db: Session, runner: Runner) -> None:
    original_hash = runner.token_hash
    db.refresh(runner, with_for_update=True)
    if not runner.active or original_hash != runner.token_hash:
        raise auth_invalid()


def lock_approval_actors(db: Session, user: User, approvals: Sequence[Approval]) -> None:
    user_ids = {user.id, *(approval.approver_id for approval in approvals)}
    db.scalars(
        select(User)
        .where(User.id.in_(user_ids))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if approvals:
        db.scalars(
            select(Card)
            .where(Card.id.in_({approval.card_id for approval in approvals}))
            .order_by(Card.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()


def require_deployable(db: Session, approval: Approval, release: ReleaseRequest) -> None:
    if approval.status == ApprovalStatus.CONSUMED:
        raise ApiError(409, ErrorCode.APPROVAL_CONSUMED, "Approval has already been consumed.")
    if approval.status == ApprovalStatus.REVOKED:
        raise ApiError(409, ErrorCode.APPROVAL_REVOKED, "Approval was revoked.")
    reasons = effective_reasons(db, approval, release)
    if reasons:
        raise ApiError(
            409, ErrorCode.INVALID_STATE, "Approval is ineffective.", details={"reasons": reasons}
        )
    if release.action == ReleaseAction.ROLLBACK:
        target = (
            db.get(Deployment, release.target_deployment_id)
            if release.target_deployment_id
            else None
        )
        if target is None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Rollback target unavailable.")
        rollback_base(db, target, release.project_id, release.device_id, release.base_deployment_id)


def artifact_hash_valid(settings: Settings, artifact: Artifact) -> bool:
    try:
        with (settings.apk_storage_dir / f"{artifact.sha256}.apk").open("rb") as stream:
            return file_digest(stream, "sha256").hexdigest() == artifact.sha256
    except OSError:
        return False


def expire_started_jobs(engine: Engine, maintenance: Engine, settings: Settings) -> None:
    cutoff = int(time()) - settings.deployment_timeout_seconds
    with allow_mutation(maintenance), Session(engine) as db, db.begin():
        jobs = db.execute(
            update(Deployment)
            .where(
                Deployment.status == DeploymentStatus.STARTED,
                Deployment.started_at <= cutoff,
            )
            .values(status=DeploymentStatus.UNKNOWN, reason="Runner report timed out.")
            .returning(Deployment.id, Deployment.request_id)
        )
        for job_id, request_id in jobs:
            release = db.get_one(ReleaseRequest, request_id)
            record_audit(
                db,
                settings.audit_key_bytes,
                actor="system:watchdog",
                action="deployment.timeout",
                entity_type="deployment",
                entity_id=job_id,
                project_id=release.project_id,
                correlation_id=str(uuid4()),
                payload={},
            )
