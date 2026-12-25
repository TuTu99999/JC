from dataclasses import asdict
from functools import partial
from hashlib import sha256
from pathlib import Path
from secrets import token_urlsafe
from tempfile import NamedTemporaryFile
from time import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse

from app.config import Settings
from app.errors import ApiError, ErrorCode, FieldError
from app.models.accounts import User
from app.models.approvals import Approval, ApprovalStatus
from app.models.inventory import ApkPolicy, Artifact, Device, Environment, Runner
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest, RequestStatus
from app.routers.accounts import project_or_404
from app.schemas.inventory import (
    ArtifactArchiveView,
    ArtifactView,
    DeviceInput,
    DeviceView,
    EnvironmentView,
    ExpectedVersion,
    NamedInput,
    PolicyInput,
    PolicyView,
    RunnerBinding,
    RunnerTokenView,
    RunnerView,
)
from app.schemas.releases import ArtifactArchiveInput
from app.security.apk_signatures import verified_certificate
from app.security.policy import (
    Action,
    hidden_resource,
    require_artifact_archive,
    require_capability,
    require_project_read,
)
from app.security.tokens import Authenticated, Database, ManageEnvironments, token_hash
from app.services.accounts import audit
from app.services.apk import (
    AndroguardApkInspector,
    ApkInspector,
    ApkMetadata,
    certificate_identity,
)
from app.services.idempotency import Idempotency, require_idempotency, require_stream_idempotency

router = APIRouter()
Key = Annotated[Idempotency, Depends(require_idempotency)]
StreamKey = Annotated[Idempotency, Depends(require_stream_idempotency)]


def row_or_404[T: (Environment, Device, Artifact, Runner)](
    db: Database, model: type[T], identifier: str, *, lock: bool = False, viewer: User | None = None
) -> T:
    row = db.get(model, identifier, with_for_update=lock)
    if row is None:
        if viewer is not None:
            raise hidden_resource(viewer, "Resource not found.")
        raise ApiError(404, ErrorCode.NOT_FOUND, "Resource not found.")
    return row


def body_hash(body: BaseModel) -> bytes:
    return sha256(body.model_dump_json().encode()).digest()


def json_response(view: BaseModel) -> JSONResponse:
    return JSONResponse(view.model_dump(mode="json"))


def check_version(version: int | None, expected: int | None) -> None:
    if expected != version:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Resource version changed.")


@router.get("/projects/{project_id}/apk-policy")
def get_policy(db: Database, identity: Authenticated, project_id: str) -> PolicyView:
    require_project_read(db, identity.user, project_id)
    policy = db.get(ApkPolicy, project_id)
    if policy is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "APK policy not found.")
    return PolicyView.model_validate(policy)


@router.put("/projects/{project_id}/apk-policy")
def set_policy(
    db: Database,
    admin: ManageEnvironments,
    request: Request,
    project_id: str,
    body: PolicyInput,
) -> PolicyView:
    project_or_404(db, project_id, lock=True)
    policy = db.get(ApkPolicy, project_id)
    check_version(policy.version if policy else None, body.expected_version)
    if policy is None:
        policy = ApkPolicy(project_id=project_id, version=1)
        db.add(policy)
    else:
        policy.version += 1
    policy.package_name = body.package_name
    policy.certificate_sha256 = body.certificate_sha256.lower()
    audit(
        db,
        request,
        admin.id,
        "apk_policy.update",
        "apk_policy",
        project_id,
        project_id,
        {"version": policy.version},
    )
    db.commit()
    return PolicyView.model_validate(policy)


@router.get("/projects/{project_id}/environments")
def list_environments(
    db: Database,
    identity: Authenticated,
    project_id: str,
) -> list[EnvironmentView]:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    rows = db.scalars(
        select(Environment).where(Environment.project_id == project_id).order_by(Environment.name)
    )
    return [EnvironmentView.model_validate(row) for row in rows]


@router.post("/projects/{project_id}/environments", response_model=EnvironmentView)
def create_environment(
    db: Database,
    admin: ManageEnvironments,
    key: Key,
    request: Request,
    project_id: str,
    body: NamedInput,
) -> Response:
    def operation() -> Response:
        project_or_404(db, project_id, lock=True)
        if db.scalar(
            select(Environment.id).where(
                Environment.project_id == project_id,
                Environment.name == body.name,
            )
        ):
            raise ApiError(
                409,
                ErrorCode.INVALID_STATE,
                "Environment already exists.",
                field_errors=[
                    FieldError(field="name", message="Tên môi trường đã tồn tại trong dự án.")
                ],
            )
        row = Environment(project_id=project_id, name=body.name)
        db.add(row)
        db.flush()
        audit(db, request, admin.id, "environment.create", "environment", row.id, project_id)
        return json_response(EnvironmentView.model_validate(row))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.get("/environments/{environment_id}/devices")
def list_devices(db: Database, identity: Authenticated, environment_id: str) -> list[DeviceView]:
    env = row_or_404(db, Environment, environment_id, viewer=identity.user)
    require_project_read(db, identity.user, env.project_id)
    rows = db.scalars(
        select(Device)
        .where(Device.environment_id == environment_id)
        .order_by(Device.name, Device.id)
    )
    return [DeviceView.model_validate(row) for row in rows]


@router.post("/environments/{environment_id}/devices", response_model=DeviceView)
def create_device(
    db: Database,
    admin: ManageEnvironments,
    key: Key,
    request: Request,
    environment_id: str,
    body: DeviceInput,
) -> Response:
    def operation() -> Response:
        env = row_or_404(db, Environment, environment_id, lock=True)
        if db.scalar(
            select(Device.id).where(
                Device.environment_id == environment_id,
                Device.serial == body.serial,
            )
        ):
            raise ApiError(
                409,
                ErrorCode.INVALID_STATE,
                "Device serial already exists.",
                field_errors=[
                    FieldError(field="serial", message="Serial đã được dùng trong môi trường này.")
                ],
            )
        row = Device(environment_id=environment_id, name=body.name, serial=body.serial)
        db.add(row)
        db.flush()
        audit(db, request, admin.id, "device.create", "device", row.id, env.project_id)
        return json_response(DeviceView.model_validate(row))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.post("/devices/{device_id}/runner")
def bind_runner(
    db: Database,
    admin: ManageEnvironments,
    request: Request,
    device_id: str,
    body: RunnerBinding,
) -> DeviceView:
    device = row_or_404(db, Device, device_id, lock=True)
    runner = row_or_404(db, Runner, body.runner_id, lock=True)
    if not runner.active:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Runner is disabled.")
    env = row_or_404(db, Environment, device.environment_id)
    busy = db.scalar(
        select(Deployment.id)
        .where(
            Deployment.device_id == device.id,
            Deployment.status.in_(
                (DeploymentStatus.PREPARED, DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN)
            ),
        )
        .limit(1)
    )
    if busy is not None:
        raise ApiError(409, ErrorCode.DEVICE_BUSY, "Device has an unfinished deployment.")
    device.runner_id = runner.id
    audit(
        db,
        request,
        admin.id,
        "device.bind_runner",
        "device",
        device.id,
        env.project_id,
        {"runner_id": runner.id},
    )
    db.commit()
    return DeviceView.model_validate(device)


@router.get("/runners")
def list_runners(db: Database, admin: ManageEnvironments) -> list[RunnerView]:
    return [
        RunnerView.model_validate(row) for row in db.scalars(select(Runner).order_by(Runner.id))
    ]


@router.post("/runners", response_model=RunnerTokenView)
def create_runner(
    db: Database, admin: ManageEnvironments, key: Key, request: Request, body: NamedInput
) -> Response:
    def operation() -> Response:
        token = token_urlsafe(32)
        row = Runner(name=body.name, token_hash=token_hash(token), created_at=int(time()))
        db.add(row)
        db.flush()
        audit(db, request, admin.id, "runner.create", "runner", row.id)
        return json_response(
            RunnerTokenView(**RunnerView.model_validate(row).model_dump(), token=token)
        )

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.post("/runners/{runner_id}/disable", response_model=RunnerView)
def disable_runner(
    db: Database,
    admin: ManageEnvironments,
    key: Key,
    request: Request,
    runner_id: str,
    body: ExpectedVersion,
) -> Response:
    def operation() -> Response:
        # Lock jobs before the runner, matching commit/report (job -> runner) lock order.
        jobs = db.scalars(
            select(Deployment)
            .where(
                Deployment.runner_id == runner_id,
                Deployment.status.in_(
                    (DeploymentStatus.PREPARED, DeploymentStatus.STARTED, DeploymentStatus.UNKNOWN)
                ),
            )
            .order_by(Deployment.id)
            .with_for_update()
        ).all()
        row = row_or_404(db, Runner, runner_id, lock=True)
        check_version(row.version, body.expected_version)
        if not row.active:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Runner is disabled.")
        running = [job.id for job in jobs if job.status != DeploymentStatus.PREPARED]
        if running:
            # A disabled runner can no longer report, so its STARTED/UNKNOWN jobs would
            # lock their devices forever. Rotate the token instead to cut off a leaked one.
            raise ApiError(
                409,
                ErrorCode.DEVICE_BUSY,
                "Runner has deployments awaiting a report; rotate its token instead.",
                details={"deployment_ids": running},
            )
        now = int(time())
        for job in jobs:
            job.status = DeploymentStatus.CANCELLED
            job.reason = "Runner was disabled."
            job.finished_at = now
        row.active = False
        row.version += 1
        audit(
            db,
            request,
            admin.id,
            "runner.disable",
            "runner",
            row.id,
            payload={"cancelled_deployment_ids": [job.id for job in jobs]},
        )
        return json_response(RunnerView.model_validate(row))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.post("/runners/{runner_id}/rotate-token", response_model=RunnerTokenView)
def rotate_runner(
    db: Database,
    admin: ManageEnvironments,
    key: Key,
    request: Request,
    runner_id: str,
    body: ExpectedVersion,
) -> Response:
    def operation() -> Response:
        row = row_or_404(db, Runner, runner_id, lock=True)
        check_version(row.version, body.expected_version)
        if not row.active:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Runner is disabled.")
        token = token_urlsafe(32)
        row.token_hash = token_hash(token)
        row.version += 1
        audit(db, request, admin.id, "runner.rotate_token", "runner", row.id)
        return json_response(
            RunnerTokenView(**RunnerView.model_validate(row).model_dump(), token=token)
        )

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


def apk_inspector() -> ApkInspector:
    return AndroguardApkInspector()


class ApkSignerView(BaseModel):
    package_name: str
    certificate_sha256: str
    version_name: str
    version_code: str
    certificate_subject: str
    debug_certificate: bool


@router.post(
    "/projects/{project_id}/apk-policy/inspect",
    response_model=ApkSignerView,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def inspect_policy_apk(
    db: Database,
    admin: ManageEnvironments,
    request: Request,
    project_id: str,
    inspector: Annotated[ApkInspector, Depends(apk_inspector)],
) -> ApkSignerView:
    """Read package and signer of an APK for the policy form. The APK is never stored."""
    await run_in_threadpool(project_or_404, db, project_id)
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/octet-stream":
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Expected application/octet-stream.")
    settings: Settings = request.app.state.settings
    await run_in_threadpool(partial(settings.apk_storage_dir.mkdir, parents=True, exist_ok=True))
    temp = await run_in_threadpool(
        partial(NamedTemporaryFile, dir=settings.apk_storage_dir, suffix=".inspect", delete=False)
    )
    path = Path(temp.name)
    size = 0
    try:
        try:
            async for chunk in request.stream():
                size += len(chunk)
                if size > settings.max_apk_bytes:
                    raise ApiError(413, ErrorCode.APK_TOO_LARGE, "APK exceeds upload limit.")
                await run_in_threadpool(partial(temp.write, chunk))
        finally:
            await run_in_threadpool(temp.close)
        if size == 0:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Empty APK.")
        metadata = await run_in_threadpool(inspector.inspect, path)
        subject, debug = certificate_identity(await run_in_threadpool(verified_certificate, path))
    finally:
        await run_in_threadpool(partial(path.unlink, missing_ok=True))
    return ApkSignerView(
        package_name=metadata.package_name,
        certificate_sha256=metadata.certificate_sha256,
        version_name=metadata.version_name,
        version_code=metadata.version_code,
        certificate_subject=subject,
        debug_certificate=debug,
    )


def register_artifact(
    db: Session,
    user_id: str,
    project_id: str,
    path: Path,
    hex_digest: str,
    size: int,
    metadata: ApkMetadata,
) -> tuple[Artifact, bool]:
    """Check the APK against the project policy and store it once per content hash."""
    policy = db.get(ApkPolicy, project_id)
    if policy is None or (metadata.package_name, metadata.certificate_sha256) != (
        policy.package_name,
        policy.certificate_sha256,
    ):
        raise ApiError(409, ErrorCode.APK_POLICY_MISMATCH, "APK does not match project policy.")
    row = db.scalar(
        select(Artifact).where(Artifact.project_id == project_id, Artifact.sha256 == hex_digest)
    )
    created = row is None
    if row is None:
        row = Artifact(
            project_id=project_id,
            sha256=hex_digest,
            size=size,
            uploaded_by=user_id,
            created_at=int(time()),
            **asdict(metadata),
        )
        db.add(row)
        db.flush()
    target = path.parent / f"{hex_digest}.apk"
    if not target.is_file():
        # Content-addressed: an existing file already holds these bytes. Replacing it
        # fails on Windows while the file is open for download.
        path.replace(target)
    return row, created


def persist_upload(
    key: Idempotency,
    request: Request,
    user: User,
    project_id: str,
    path: Path,
    digest: bytes,
    size: int,
    inspector: ApkInspector,
) -> Response:
    db = key.session

    def operation() -> Response:
        if size == 0:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                "Empty APK.",
                field_errors=[
                    FieldError(field="file", message="Tệp APK đang trống. Chọn tệp khác.")
                ],
            )
        metadata = inspector.inspect(path)
        project_or_404(db, project_id, lock=True)
        require_capability(db, user, project_id, Action.ARTIFACT_UPLOAD)
        row, created = register_artifact(
            db, user.id, project_id, path, digest.hex(), size, metadata
        )
        if created:
            audit(
                db,
                request,
                user.id,
                "artifact.upload",
                "artifact",
                row.id,
                project_id,
                {"sha256": row.sha256},
            )
        return json_response(ArtifactView.model_validate(row))

    return key.execute(f"user:{user.id}", digest, operation)


@router.post(
    "/artifacts",
    response_model=ArtifactView,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def upload_artifact(
    db: Database,
    identity: Authenticated,
    key: StreamKey,
    request: Request,
    project_id: str,
    inspector: Annotated[ApkInspector, Depends(apk_inspector)],
) -> Response:
    await run_in_threadpool(
        require_capability, db, identity.user, project_id, Action.ARTIFACT_UPLOAD
    )
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/octet-stream":
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Expected application/octet-stream.")
    settings: Settings = request.app.state.settings
    await run_in_threadpool(partial(settings.apk_storage_dir.mkdir, parents=True, exist_ok=True))
    temp = await run_in_threadpool(
        partial(NamedTemporaryFile, dir=settings.apk_storage_dir, suffix=".upload", delete=False)
    )
    path = Path(temp.name)
    digest = sha256()
    size = 0
    try:
        try:
            async for chunk in request.stream():
                size += len(chunk)
                if size > settings.max_apk_bytes:
                    raise ApiError(413, ErrorCode.APK_TOO_LARGE, "APK exceeds upload limit.")
                digest.update(chunk)
                await run_in_threadpool(partial(temp.write, chunk))
        finally:
            await run_in_threadpool(temp.close)
        return await run_in_threadpool(
            persist_upload,
            key,
            request,
            identity.user,
            project_id,
            path,
            digest.digest(),
            size,
            inspector,
        )
    finally:
        await run_in_threadpool(partial(path.unlink, missing_ok=True))


@router.get("/artifacts")
def list_artifacts(db: Database, identity: Authenticated, project_id: str) -> list[ArtifactView]:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    rows = db.scalars(
        select(Artifact)
        .where(Artifact.project_id == project_id)
        .order_by(Artifact.created_at.desc())
    )
    return [ArtifactView.model_validate(row) for row in rows]


@router.get("/projects/{project_id}/artifacts")
def list_project_artifacts(
    db: Database,
    identity: Authenticated,
    project_id: str,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ArtifactArchiveView]:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    statement = select(Artifact).where(Artifact.project_id == project_id)
    if not include_archived:
        statement = statement.where(Artifact.archived_at.is_(None))
    rows = db.scalars(
        statement.order_by(Artifact.created_at.desc(), Artifact.id).limit(limit).offset(offset)
    )
    return [ArtifactArchiveView.model_validate(row) for row in rows]


@router.post("/artifacts/{artifact_id}/archive", response_model=ArtifactArchiveView)
def archive_artifact(
    db: Database, identity: Authenticated, key: Key, artifact_id: str, body: ArtifactArchiveInput
) -> Response:
    return change_archive_state(db, identity.user, key, artifact_id, body, archive=True)


@router.post("/artifacts/{artifact_id}/restore", response_model=ArtifactArchiveView)
def restore_artifact(
    db: Database, identity: Authenticated, key: Key, artifact_id: str, body: ArtifactArchiveInput
) -> Response:
    return change_archive_state(db, identity.user, key, artifact_id, body, archive=False)


def change_archive_state(
    db: Database,
    user: User,
    key: Idempotency,
    artifact_id: str,
    body: ArtifactArchiveInput,
    *,
    archive: bool,
) -> Response:
    artifact = row_or_404(db, Artifact, artifact_id, viewer=user)
    require_artifact_archive(db, user, artifact)

    def operation() -> Response:
        project_or_404(db, artifact.project_id, lock=True)
        db.refresh(artifact, with_for_update=True)
        db.refresh(user, with_for_update=True)
        require_artifact_archive(db, user, artifact)
        if body.expected_version is not None:
            check_version(artifact.version, body.expected_version)
        if archive == (artifact.archived_at is not None):
            raise ApiError(
                409, ErrorCode.INVALID_STATE, "Artifact is already in the requested state."
            )
        if archive:
            consumed = (
                select(Approval.id)
                .where(
                    Approval.request_id == ReleaseRequest.id,
                    Approval.revision == ReleaseRequest.revision,
                    Approval.status == ApprovalStatus.CONSUMED,
                )
                .exists()
            )
            in_use = db.scalar(
                select(
                    select(ReleaseRequest.id)
                    .where(
                        ReleaseRequest.artifact_id == artifact_id,
                        ReleaseRequest.status.in_(
                            (
                                RequestStatus.DRAFT,
                                RequestStatus.PENDING_APPROVAL,
                                RequestStatus.PARTIALLY_APPROVED,
                                RequestStatus.APPROVED,
                            )
                        ),
                        ~consumed,
                    )
                    .exists()
                )
            )
            if in_use:
                raise ApiError(
                    409, ErrorCode.ARTIFACT_IN_USE, "Artifact has an unfinished request."
                )
        artifact.archived_at = int(time()) if archive else None
        artifact.archived_by = user.id if archive else None
        artifact.archive_reason = body.reason if archive else None
        artifact.version += 1
        action = "artifact.archive" if archive else "artifact.restore"
        audit(
            db,
            key.request,
            user.id,
            action,
            "artifact",
            artifact_id,
            artifact.project_id,
            {"reason": body.reason, "version": artifact.version},
        )
        return json_response(ArtifactArchiveView.model_validate(artifact))

    return key.execute(f"user:{user.id}", body_hash(body), operation)


@router.get("/artifacts/{artifact_id}")
def get_artifact(db: Database, identity: Authenticated, artifact_id: str) -> ArtifactView:
    row = row_or_404(db, Artifact, artifact_id, viewer=identity.user)
    require_project_read(db, identity.user, row.project_id)
    return ArtifactView.model_validate(row)


@router.get(
    "/artifacts/{artifact_id}/download",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"},
                }
            }
        }
    },
)
def download_artifact(
    db: Database,
    identity: Authenticated,
    request: Request,
    artifact_id: str,
) -> FileResponse:
    row = row_or_404(db, Artifact, artifact_id, viewer=identity.user)
    require_project_read(db, identity.user, row.project_id)
    settings: Settings = request.app.state.settings
    filename = f"{row.sha256}.apk"
    path = settings.apk_storage_dir / filename
    if not path.is_file():
        raise ApiError(404, ErrorCode.NOT_FOUND, "APK file not found.")
    return FileResponse(path, media_type="application/octet-stream", filename=filename)
