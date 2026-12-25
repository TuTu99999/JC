from time import time

from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, select

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.inventory import Environment
from app.models.release_controls import ApprovalPolicy, ReleaseControl
from app.routers.accounts import project_or_404
from app.routers.inventory import Key, body_hash, check_version, json_response
from app.routers.releases import get_release
from app.schemas.inventory import ExpectedVersion
from app.schemas.release_controls import (
    ApprovalGroupView,
    ApprovalPolicyInput,
    ApprovalPolicyView,
    EnvironmentApprovalPolicy,
    ReleaseControlView,
)
from app.schemas.releases import Reason
from app.security.policy import require_project_read
from app.security.tokens import Authenticated, Database, ManageReleaseControl
from app.services.accounts import audit
from app.services.release_controls import active_group, group_view, invalidate_project_rounds

router = APIRouter()


class ControlInput(ExpectedVersion):
    reason: Reason


def policy_view(db: Database, project_id: str, version: int) -> ApprovalPolicyView:
    db.flush()
    policies = {
        row.environment_id: row.required_approvals
        for row in db.scalars(select(ApprovalPolicy).where(ApprovalPolicy.project_id == project_id))
    }
    ids = db.scalars(
        select(Environment.id)
        .where(Environment.project_id == project_id)
        .order_by(Environment.name, Environment.id)
    )
    return ApprovalPolicyView(
        project_id=project_id,
        policy_version=version,
        environments=[
            EnvironmentApprovalPolicy.model_validate(
                {
                    "environment_id": identifier,
                    "required_approvals": policies.get(identifier, 1),
                }
            )
            for identifier in ids
        ],
    )


@router.get("/projects/{project_id}/approval-policy")
def approval_policy(db: Database, identity: Authenticated, project_id: str) -> ApprovalPolicyView:
    require_project_read(db, identity.user, project_id)
    project = project_or_404(db, project_id)
    return policy_view(db, project.id, project.approval_policy_version)


@router.put("/projects/{project_id}/approval-policy", response_model=ApprovalPolicyView)
def set_approval_policy(
    db: Database,
    admin: ManageReleaseControl,
    key: Key,
    request: Request,
    project_id: str,
    body: ApprovalPolicyInput,
) -> Response:
    def operation() -> Response:
        project = project_or_404(db, project_id, lock=True)
        check_version(project.approval_policy_version, body.expected_version)
        ids = set(db.scalars(select(Environment.id).where(Environment.project_id == project_id)))
        by_id = {row.environment_id: row.required_approvals for row in body.environments}
        if len(by_id) != len(body.environments) or not by_id.keys() <= ids:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid approval policy environments.")
        current = policy_view(db, project_id, project.approval_policy_version)
        previous = {row.environment_id: row.required_approvals for row in current.environments}
        if previous != {identifier: by_id.get(identifier, 1) for identifier in ids}:
            project.approval_policy_version += 1
            db.execute(delete(ApprovalPolicy).where(ApprovalPolicy.project_id == project_id))
            db.add_all(
                [
                    ApprovalPolicy(
                        project_id=project_id,
                        environment_id=identifier,
                        required_approvals=count,
                        version=project.approval_policy_version,
                    )
                    for identifier, count in by_id.items()
                    if count != 1
                ]
            )
            invalidate_project_rounds(db, project_id)
        audit(
            db,
            request,
            admin.id,
            "approval_policy.update",
            "project",
            project_id,
            project_id,
            {"version": project.approval_policy_version},
        )
        return json_response(policy_view(db, project_id, project.approval_policy_version))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


def control_view(db: Database, project_id: str, row: ReleaseControl | None) -> ReleaseControlView:
    if row is None:
        return ReleaseControlView(
            project_id=project_id,
            frozen=False,
            version=1,
            reason=None,
            changed_by=None,
            changed_at=None,
        )
    view = ReleaseControlView.model_validate(row)
    if row.changed_by:
        actor = db.get(User, row.changed_by)
        view.changed_by_username = actor.username if actor else None
    return view


@router.get("/projects/{project_id}/release-control")
def release_control(db: Database, identity: Authenticated, project_id: str) -> ReleaseControlView:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    return control_view(db, project_id, db.get(ReleaseControl, project_id))


def change_control(
    db: Database,
    admin: ManageReleaseControl,
    key: Key,
    request: Request,
    project_id: str,
    body: ControlInput,
    *,
    frozen: bool,
) -> Response:
    def operation() -> Response:
        project_or_404(db, project_id, lock=True)
        row = db.get(ReleaseControl, project_id, with_for_update=True)
        old = control_view(db, project_id, row)
        check_version(old.version, body.expected_version)
        if old.frozen == frozen:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Project is already in this state.")
        if row is None:
            row = ReleaseControl(project_id=project_id)
            db.add(row)
        row.frozen = frozen
        row.version = old.version + 1
        row.reason = body.reason
        row.changed_by = admin.id
        row.changed_at = int(time())
        if frozen:
            invalidate_project_rounds(db, project_id)
        audit(
            db,
            request,
            admin.id,
            "project.freeze" if frozen else "project.unfreeze",
            "project",
            project_id,
            project_id,
            {"reason": row.reason, "version": row.version},
        )
        return json_response(control_view(db, project_id, row))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.post("/projects/{project_id}/freeze", response_model=ReleaseControlView)
def freeze(
    db: Database,
    admin: ManageReleaseControl,
    key: Key,
    request: Request,
    project_id: str,
    body: ControlInput,
) -> Response:
    return change_control(db, admin, key, request, project_id, body, frozen=True)


@router.post("/projects/{project_id}/unfreeze", response_model=ReleaseControlView)
def unfreeze(
    db: Database,
    admin: ManageReleaseControl,
    key: Key,
    request: Request,
    project_id: str,
    body: ControlInput,
) -> Response:
    return change_control(db, admin, key, request, project_id, body, frozen=False)


@router.get("/release-requests/{request_id}/approval-group")
def approval_group(db: Database, identity: Authenticated, request_id: str) -> ApprovalGroupView:
    release = get_release(db, identity.user, request_id)
    group = active_group(db, release)
    if group is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Approval group not found.")
    return group_view(db, group, release)
