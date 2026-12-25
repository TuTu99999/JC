import json
import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import func, select
from starlette.responses import JSONResponse

from app.errors import ApiError, ErrorCode
from app.models.diagnostics import (
    ACTIVE_STATES,
    DiagnosticCase,
    DiagnosticCollectionTask,
    DiagnosticEvidence,
)
from app.models.inventory import Device
from app.routers.inventory import Key, body_hash
from app.schemas.diagnostics import (
    CaseContext,
    CaseInput,
    CasePage,
    CaseVersion,
    CaseView,
    CollectionResult,
    CollectionView,
    EvidencePage,
    EvidenceView,
)
from app.security.runner_tokens import RunnerIdentity
from app.security.tokens import Authenticated, Database
from app.services.accounts import audit
from app.services.diagnostics import service as svc
from app.services.diagnostics.pdf import build_pdf
from app.services.diagnostics.redaction import redact

router = APIRouter()


@router.post("/deployments/{deployment_id}/diagnostic-cases", response_model=CaseView)
def create_case(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    deployment_id: str,
    body: CaseInput,
) -> Response:
    settings = request.app.state.settings
    if not settings.diagnostics_enabled:
        raise ApiError(503, ErrorCode.BACKEND_UNAVAILABLE, "Investigations are disabled.")
    job, release = svc.deployment_context(db, identity.user, deployment_id, create=True)

    def operation() -> Response:
        db.refresh(job, with_for_update=True)
        active = db.scalar(
            select(DiagnosticCase).where(
                DiagnosticCase.deployment_id == job.id,
                DiagnosticCase.status.in_(ACTIVE_STATES),
            )
        )
        if active:
            return JSONResponse(
                svc.view(db, active, identity.user, settings).model_dump(mode="json")
            )
        captured = svc.snapshot(db, job, release)
        row = DiagnosticCase(
            deployment_id=job.id,
            project_id=release.project_id,
            device_id=job.device_id,
            runner_id=job.runner_id,
            created_by=identity.user.id,
            description=redact(body.description, 1000),
            snapshot=json.dumps(captured),
            status="COLLECTING",
            created_at=svc.now(),
            updated_at=svc.now(),
            deadline=svc.now() + settings.diagnostics_deadline_seconds,
        )
        db.add(row)
        db.flush()
        # These are explicit allowlisted facts, never card/profile records or tokens.
        public = {
            k: v
            for k, v in captured.items()
            if k
            not in ("requester_id", "runner_id", "request_id", "device_id", "current_deployment_id")
        }
        svc.add_evidence(db, row, "SNAPSHOT", "APK và môi trường phát hành", json.dumps(public))
        svc.add_evidence(
            db,
            row,
            "INSTALL",
            "Kết quả cài đặt",
            json.dumps(
                {
                    "status": job.status,
                    "installed_sha256": job.installed_sha256,
                    "version_code": job.observed_version_code,
                    "message": job.reason,
                }
            ),
        )
        db.add(
            DiagnosticCollectionTask(
                case_id=row.id,
                runner_id=job.runner_id,
                status="PENDING",
                expires_at=svc.now() + 45,
            )
        )
        audit(
            db,
            request,
            identity.user.id,
            "diagnostic.create",
            "diagnostic_case",
            row.id,
            row.project_id,
            {"deployment_id": job.id},
        )
        return JSONResponse(
            svc.view(db, row, identity.user, settings).model_dump(mode="json"), status_code=202
        )

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.get("/deployments/{deployment_id}/diagnostic-cases", response_model=CasePage)
def list_cases(
    db: Database,
    identity: Authenticated,
    request: Request,
    deployment_id: str,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=10)] = 10,
) -> CasePage:
    job, release = svc.deployment_context(db, identity.user, deployment_id)
    rows = db.scalars(
        select(DiagnosticCase)
        .where(
            DiagnosticCase.deployment_id == job.id,
        )
        .order_by(DiagnosticCase.created_at.desc(), DiagnosticCase.id.desc())
        .offset(offset)
        .limit(limit)
    )
    total = (
        db.scalar(
            select(func.count())
            .select_from(DiagnosticCase)
            .where(
                DiagnosticCase.deployment_id == job.id,
            )
        )
        or 0
    )
    settings = request.app.state.settings
    return CasePage(
        items=[svc.view(db, c, identity.user, settings) for c in rows],
        total=total,
        can_create=svc.can_create(db, identity.user, release),
        provider_ready=bool(settings.diagnostic_key()),
        context=CaseContext.model_validate(svc.snapshot(db, job, release)),
    )


@router.get("/diagnostic-cases/{case_id}", response_model=CaseView)
def read_case(db: Database, identity: Authenticated, request: Request, case_id: str) -> CaseView:
    return svc.view(
        db, svc.get_case(db, identity.user, case_id), identity.user, request.app.state.settings
    )


@router.get("/diagnostic-cases/{case_id}/evidence", response_model=EvidencePage)
def list_evidence(
    db: Database,
    identity: Authenticated,
    case_id: str,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=10)] = 10,
) -> EvidencePage:
    case = svc.get_case(db, identity.user, case_id)
    rows = [
        EvidenceView.model_validate(e, from_attributes=True)
        for e in db.scalars(
            select(DiagnosticEvidence)
            .where(DiagnosticEvidence.case_id == case.id)
            .order_by(DiagnosticEvidence.captured_at, DiagnosticEvidence.id)
            .offset(offset)
            .limit(limit)
        )
    ]
    total = (
        db.scalar(
            select(func.count())
            .select_from(DiagnosticEvidence)
            .where(
                DiagnosticEvidence.case_id == case.id,
            )
        )
        or 0
    )
    return EvidencePage(items=rows, total=total)


@router.get("/diagnostic-cases/{case_id}/evidence/{evidence_id}", response_model=EvidenceView)
def read_evidence(
    db: Database, identity: Authenticated, case_id: str, evidence_id: str
) -> EvidenceView:
    case = svc.get_case(db, identity.user, case_id)
    row = db.get(DiagnosticEvidence, evidence_id)
    if row is None or row.case_id != case.id:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Evidence not found in this investigation.")
    return EvidenceView.model_validate(row, from_attributes=True)


@router.get(
    "/diagnostic-cases/{case_id}/report.pdf", response_class=Response, include_in_schema=False
)
@router.get(
    "/diagnostic-cases/{case_id}/report",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}},
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            }
        }
    },
)
def download_pdf(
    db: Database,
    identity: Authenticated,
    request: Request,
    case_id: str,
    version: Annotated[int, Query(ge=1)],
    binary: bool = False,
) -> Response:
    case = svc.get_case(db, identity.user, case_id)
    if case.report is None or case.version != version:
        raise ApiError(
            409, ErrorCode.VERSION_CONFLICT, "Saved report is not available at this version."
        )
    evidence = [
        EvidenceView.model_validate(e, from_attributes=True)
        for e in db.scalars(
            select(DiagnosticEvidence)
            .where(DiagnosticEvidence.case_id == case.id)
            .order_by(DiagnosticEvidence.captured_at, DiagnosticEvidence.id)
        )
    ]
    result = build_pdf(
        svc.view(db, case, identity.user, request.app.state.settings),
        evidence,
        request.app.state.settings,
    )
    generated_at = datetime.fromtimestamp(case.updated_at, timezone(timedelta(hours=7))).strftime(
        "%d-%m-%Y_%H-%M-%S"
    )
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if not binary:
        headers["Content-Disposition"] = (
            f'attachment; filename="ReleasePass_Bao-cao-su-co_{generated_at}_v{version}.pdf"'
        )
    return Response(
        result,
        media_type="application/octet-stream" if binary else "application/pdf",
        headers=headers,
    )


@router.post("/diagnostic-cases/{case_id}/cancel", response_model=CaseView)
def cancel_case(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    case_id: str,
    body: CaseVersion,
) -> Response:
    case = svc.get_case(db, identity.user, case_id, lock=True)
    if case.created_by != identity.user.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Only the opener can cancel this investigation.")

    def operation() -> Response:
        db.refresh(case, with_for_update=True)
        if case.version != body.expected_version or case.status not in ACTIVE_STATES:
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Investigation state changed.")
        case.status, case.updated_at = "CANCELLED", svc.now()
        case.version += 1
        audit(
            db,
            request,
            identity.user.id,
            "diagnostic.cancel",
            "diagnostic_case",
            case.id,
            case.project_id,
        )
        return JSONResponse(
            svc.view(db, case, identity.user, request.app.state.settings).model_dump(mode="json")
        )

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/runner/diagnostic-tasks/claim", response_model=CollectionView | None)
def claim_collection(db: Database, runner: RunnerIdentity, key: Key) -> Response:
    def operation() -> Response:
        for _ in range(10):
            result = _claim_collection(db, runner)
            if result is not None:
                return JSONResponse(result.model_dump(mode="json"))
            db.flush()
            pending = db.scalar(
                select(DiagnosticCollectionTask.id)
                .where(
                    DiagnosticCollectionTask.runner_id == runner.id,
                    DiagnosticCollectionTask.status == "PENDING",
                    DiagnosticCollectionTask.expires_at > svc.now(),
                )
                .limit(1)
            )
            if pending is None:
                break
        return JSONResponse(None)

    return key.execute(f"runner:{runner.id}", sha256(b"claim").digest(), operation)


def _claim_collection(db: Database, runner: RunnerIdentity) -> CollectionView | None:
    task = db.scalar(
        select(DiagnosticCollectionTask)
        .where(
            DiagnosticCollectionTask.runner_id == runner.id,
            DiagnosticCollectionTask.status.in_(("PENDING", "CLAIMED")),
            DiagnosticCollectionTask.lease_until < svc.now(),
            DiagnosticCollectionTask.expires_at > svc.now(),
        )
        .order_by(DiagnosticCollectionTask.expires_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if task is None:
        return None
    case = db.get_one(DiagnosticCase, task.case_id)
    svc.assert_actor(db, case)
    device = db.get_one(Device, case.device_id)
    if (
        case.status != "COLLECTING"
        or device.runner_id != runner.id
        or svc.context_changed(db, case)
    ):
        task.status = "CANCELLED"
        return None
    token = secrets.token_urlsafe(32)
    task.status, task.claim_hash = "CLAIMED", sha256(token.encode()).digest()
    task.lease_until = min(svc.now() + 35, task.expires_at)
    snap = svc.unpack(case.snapshot)
    return CollectionView(
        id=task.id,
        case_id=case.id,
        serial=device.serial,
        package_name=snap["package_name"],
        expected_sha256=snap["artifact_sha256"],
        expected_version_code=snap["version_code"],
        runtime_allowed=snap["is_current_deployment"] and snap["deployment_status"] == "SUCCEEDED",
        window_start=max(0, case.created_at - 300),
        window_end=case.created_at + 60,
        claim_token=token,
    )


@router.post("/runner/diagnostic-tasks/{task_id}/finish")
def finish_collection(
    db: Database, runner: RunnerIdentity, key: Key, task_id: str, body: CollectionResult
) -> Response:
    return key.execute(
        f"runner:{runner.id}",
        body_hash(body),
        lambda: JSONResponse(_finish_collection(db, runner, task_id, body)),
    )


def _finish_collection(
    db: Database, runner: RunnerIdentity, task_id: str, body: CollectionResult
) -> dict[str, bool]:
    task = db.get(DiagnosticCollectionTask, task_id, with_for_update=True)
    if task is None or task.runner_id != runner.id:
        raise ApiError(403, ErrorCode.FORBIDDEN, "Collection scope mismatch.")
    if not task.claim_hash or not secrets.compare_digest(
        task.claim_hash, sha256(body.claim_token.encode()).digest()
    ):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Collection claim mismatch.")
    case = db.get_one(DiagnosticCase, task.case_id, with_for_update=True)
    svc.assert_actor(db, case)
    if task.status == "DONE":
        return {"saved": True}
    if case.status != "COLLECTING" or task.lease_until < svc.now() or svc.context_changed(db, case):
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Collection context changed or expired.")
    if len({e.kind for e in body.evidence}) != len(body.evidence):
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Duplicate evidence kinds.")
    for item in body.evidence:
        if item.captured_at > svc.now() + 60 or item.captured_at < case.created_at:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid evidence timestamp.")
        svc.add_evidence(
            db,
            case,
            item.kind,
            "Thiết bị được quan sát" if item.kind == "DEVICE" else "Log ứng dụng",
            item.content,
            item.captured_at,
        )
    if body.error_code:
        case.error_code = body.error_code
        svc.add_evidence(db, case, "COLLECTOR", "Giới hạn thu thập", body.error_code)
    task.status = "DONE"
    case.updated_at = svc.now()
    return {"saved": True}
