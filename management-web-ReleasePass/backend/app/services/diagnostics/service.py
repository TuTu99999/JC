import json
from hashlib import sha256
from time import time
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.accounts import Project, User
from app.models.diagnostics import DiagnosticAgentRun, DiagnosticCase, DiagnosticEvidence
from app.models.inventory import Artifact, Device
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest
from app.schemas.diagnostics import AgentView, AnalysisResult, CaseContext, CaseStatus, CaseView
from app.security.policy import Action, has_capability, require_capability
from app.services.diagnostics.redaction import redact


def now() -> int:
    return int(time())


def unpack(value: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(value)
    return result


def can_create(db: Session, user: User, release: ReleaseRequest) -> bool:
    return (
        user.active
        and user.archived_at is None
        and (
            has_capability(db, user, release.project_id, Action.REQUEST_REVIEW)
            or (
                release.requester_id == user.id
                and has_capability(db, user, release.project_id, Action.REQUEST_MANAGE_OWN)
            )
        )
    )


def deployment_context(
    db: Session,
    user: User,
    deployment_id: str,
    *,
    create: bool = False,
) -> tuple[Deployment, ReleaseRequest]:
    job = db.get(Deployment, deployment_id)
    if job is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Deployment not found.")
    release = db.get_one(ReleaseRequest, job.request_id)
    require_capability(db, user, release.project_id, Action.DIAGNOSTICS_READ)
    if create and not can_create(db, user, release):
        raise ApiError(
            403, ErrorCode.FORBIDDEN, "Diagnostic creation requires project role and ownership."
        )
    return job, release


def get_case(db: Session, user: User, case_id: str, *, lock: bool = False) -> DiagnosticCase:
    case = db.get(DiagnosticCase, case_id, with_for_update=lock)
    if case is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Investigation not found.")
    require_capability(db, user, case.project_id, Action.DIAGNOSTICS_READ)
    return case


def assert_actor(db: Session, case: DiagnosticCase) -> None:
    actor = db.get_one(User, case.created_by, populate_existing=True)
    release = db.get_one(ReleaseRequest, case_deployment(db, case).request_id)
    if not can_create(db, actor, release):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Investigation authorization revoked.")


def case_deployment(db: Session, case: DiagnosticCase) -> Deployment:
    return db.get_one(Deployment, case.deployment_id)


def snapshot(db: Session, job: Deployment, release: ReleaseRequest) -> dict[str, Any]:
    artifact = db.get_one(Artifact, release.artifact_id)
    device = db.get_one(Device, job.device_id)
    project = db.get_one(Project, release.project_id)
    baseline = db.scalar(
        select(Deployment)
        .join(ReleaseRequest, Deployment.request_id == ReleaseRequest.id)
        .join(Artifact, ReleaseRequest.artifact_id == Artifact.id)
        .where(
            ReleaseRequest.project_id == release.project_id,
            Artifact.package_name == artifact.package_name,
            Deployment.device_id == job.device_id,
            Deployment.id != job.id,
            Deployment.status == DeploymentStatus.SUCCEEDED,
            Deployment.finished_at < (job.finished_at or job.prepared_at),
        )
        .order_by(Deployment.finished_at.desc())
        .limit(1)
    )
    previous: Artifact | None = None
    if baseline:
        previous = db.get_one(Artifact, db.get_one(ReleaseRequest, baseline.request_id).artifact_id)
    return {
        "project_name": project.name,
        "project_id": project.id,
        "request_id": release.id,
        "requester_id": release.requester_id,
        "deployment_id": job.id,
        "device_name": device.name,
        "device_id": device.id,
        "runner_id": job.runner_id,
        "serial": device.serial,
        "current_deployment_id": device.current_deployment_id,
        "is_current_deployment": device.current_deployment_id == job.id,
        "request_revision": release.revision,
        "artifact_id": artifact.id,
        "package_name": artifact.package_name,
        "version_name": artifact.version_name,
        "version_code": artifact.version_code,
        "artifact_sha256": artifact.sha256,
        "certificate_sha256": artifact.certificate_sha256,
        "min_sdk": artifact.min_sdk,
        "target_sdk": artifact.target_sdk,
        "permissions": artifact.permissions,
        "deployment_status": job.status,
        "installed_sha256": job.installed_sha256,
        "observed_version_code": job.observed_version_code,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
        "baseline_version": previous.version_name if previous else None,
        "baseline_deployment_id": baseline.id if baseline else None,
        "baseline_permissions": previous.permissions if previous else [],
        "comparison": {
            "permissions_added": sorted(
                set(artifact.permissions) - set(previous.permissions if previous else [])
            ),
            "permissions_removed": sorted(
                set(previous.permissions if previous else []) - set(artifact.permissions)
            ),
            "certificate_matches_baseline": previous.certificate_sha256
            == artifact.certificate_sha256
            if previous
            else None,
            "apk_hash_matches_install_report": job.installed_sha256 == artifact.sha256
            if job.installed_sha256
            else None,
            "version_matches_install_report": job.observed_version_code == artifact.version_code
            if job.observed_version_code
            else None,
        },
    }


def context_changed(db: Session, case: DiagnosticCase) -> bool:
    original = unpack(case.snapshot)
    device = db.get_one(Device, case.device_id)
    job = case_deployment(db, case)
    release = db.get_one(ReleaseRequest, job.request_id)
    return (
        device.runner_id != case.runner_id
        or device.current_deployment_id != original["current_deployment_id"]
        or release.revision != original["request_revision"]
        or release.artifact_id != original["artifact_id"]
        or job.status != original["deployment_status"]
        or job.finished_at != original["finished_at"]
        or job.installed_sha256 != original["installed_sha256"]
    )


def add_evidence(
    db: Session,
    case: DiagnosticCase,
    kind: str,
    label: str,
    content: str,
    captured_at: int | None = None,
) -> DiagnosticEvidence:
    existing = db.scalar(
        select(DiagnosticEvidence).where(
            DiagnosticEvidence.case_id == case.id,
            DiagnosticEvidence.kind == kind,
        )
    )
    if existing:
        return existing
    safe = redact(content)
    row = DiagnosticEvidence(
        case_id=case.id,
        kind=kind,
        label=label,
        captured_at=captured_at or now(),
        content=safe,
        sha256=sha256(safe.encode()).hexdigest(),
    )
    db.add(row)
    db.flush()
    return row


def view(db: Session, case: DiagnosticCase, user: User, settings: Settings) -> CaseView:
    runs = db.scalars(
        select(DiagnosticAgentRun)
        .where(
            DiagnosticAgentRun.case_id == case.id,
        )
        .order_by(DiagnosticAgentRun.started_at, DiagnosticAgentRun.id)
    ).all()
    release = db.get_one(ReleaseRequest, case_deployment(db, case).request_id)
    return CaseView(
        id=case.id,
        deployment_id=case.deployment_id,
        status=cast(CaseStatus, case.status),
        version=case.version,
        created_at=case.created_at,
        updated_at=case.updated_at,
        error_code=case.error_code,
        description=case.description,
        context=CaseContext.model_validate(unpack(case.snapshot)),
        context_changed=context_changed(db, case),
        report=AnalysisResult.model_validate_json(case.report) if case.report else None,
        agents=[AgentView.model_validate(run, from_attributes=True) for run in runs],
        can_cancel=case.created_by == user.id
        and case.status in ("QUEUED", "COLLECTING", "ANALYZING", "REVIEWING"),
        can_create=can_create(db, user, release),
        provider_ready=bool(settings.diagnostic_key()),
    )
