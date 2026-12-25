"""GitHub Actions setup for a project, managed by the project's Developers."""

from time import time
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.ci import CiBuild, CiIdentity, CiSource
from app.routers.accounts import project_or_404
from app.routers.inventory import apk_inspector
from app.security.policy import Action, has_capability
from app.security.tokens import Authenticated, Database
from app.services.accounts import audit
from app.services.apk import ApkInspector
from app.services.ci_builds import sync_project

router = APIRouter()
REPOSITORY = r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$"
LOGIN = r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$"


class CiSourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository: str = Field(pattern=REPOSITORY)
    artifact_name: str = Field(default="releasepass-apk", pattern=r"^[\w.-]{1,100}$")
    # Omitted when only the repository or artifact name changes.
    token: str | None = Field(default=None, min_length=20, max_length=255, pattern=r"^\S+$")


class CiIdentityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    github_login: str = Field(pattern=LOGIN)


class CiIdentityView(BaseModel):
    github_login: str
    user_id: str
    username: str


class CiBuildView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    run_id: int
    run_number: int
    run_url: str
    repository: str
    status: str
    reason: str | None
    artifact_id: str | None
    developer_id: str | None
    commit_sha: str
    branch: str | None
    actor: str
    commit_message: str | None
    built_at: int
    imported_at: int


class CiView(BaseModel):
    repository: str | None
    artifact_name: str | None
    connected_at: int | None
    last_sync_at: int | None
    last_error: str | None
    identities: list[CiIdentityView]
    builds: list[CiBuildView]


def view(db: Database, project_id: str) -> CiView:
    source = db.get(CiSource, project_id)
    identities = db.execute(
        select(CiIdentity.github_login, CiIdentity.user_id, User.username)
        .join(User, User.id == CiIdentity.user_id)
        .where(CiIdentity.project_id == project_id)
        .order_by(CiIdentity.github_login)
    )
    builds = db.scalars(
        select(CiBuild)
        .where(CiBuild.project_id == project_id)
        .order_by(CiBuild.run_id.desc())
        .limit(20)
    )
    return CiView(
        repository=source.repository if source else None,
        artifact_name=source.artifact_name if source else None,
        connected_at=source.connected_at if source else None,
        last_sync_at=source.last_sync_at if source else None,
        last_error=source.last_error if source else None,
        identities=[
            CiIdentityView(github_login=a, user_id=b, username=c) for a, b, c in identities
        ],
        builds=[CiBuildView.model_validate(row) for row in builds],
    )


def require_developer(db: Database, user: User, project_id: str) -> None:
    """The project's Developers own its GitHub link; nobody else reads or changes it."""
    project_or_404(db, project_id)
    if not has_capability(db, user, project_id, Action.ARTIFACT_UPLOAD):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Project Developer access required.")


@router.get("/projects/{project_id}/ci", response_model=CiView)
def get_ci(db: Database, identity: Authenticated, project_id: str) -> CiView:
    require_developer(db, identity.user, project_id)
    return view(db, project_id)


@router.put("/projects/{project_id}/ci", response_model=CiView)
def set_ci(
    db: Database, identity: Authenticated, request: Request, project_id: str, body: CiSourceInput
) -> CiView:
    require_developer(db, identity.user, project_id)
    project_or_404(db, project_id, lock=True)
    source = db.get(CiSource, project_id, with_for_update=True)
    if source is None:
        if body.token is None:
            raise ApiError(422, ErrorCode.VALIDATION_ERROR, "A GitHub token is required.")
        source = CiSource(project_id=project_id, connected_at=int(time()))
        db.add(source)
    if source.repository != body.repository:
        source.connected_at = int(time())  # only runs after (re)connecting are imported
    source.repository, source.artifact_name = body.repository, body.artifact_name
    if body.token is not None:
        source.token = body.token
    source.last_error = None
    payload = {
        "repository": body.repository,
        "artifact_name": body.artifact_name,
        "token_changed": body.token is not None,
    }
    audit(
        db, request, identity.user.id, "ci.source_set", "project", project_id, project_id, payload
    )
    db.commit()
    return view(db, project_id)


@router.delete("/projects/{project_id}/ci", status_code=204)
def remove_ci(db: Database, identity: Authenticated, request: Request, project_id: str) -> Response:
    require_developer(db, identity.user, project_id)
    project_or_404(db, project_id, lock=True)
    source = db.get(CiSource, project_id)
    if source is not None:
        db.delete(source)
        audit(db, request, identity.user.id, "ci.source_removed", "project", project_id, project_id)
        db.commit()
    return Response(status_code=204)


@router.put("/projects/{project_id}/ci/me", response_model=CiView)
def link_my_account(
    db: Database, identity: Authenticated, request: Request, project_id: str, body: CiIdentityInput
) -> CiView:
    """Link the caller's own GitHub account; builds they push are imported as theirs."""
    require_developer(db, identity.user, project_id)
    project_or_404(db, project_id, lock=True)
    login = body.github_login.lower()
    row = db.get(CiIdentity, (project_id, login))
    if row is not None and row.user_id != identity.user.id:
        # First claim wins: nobody takes over another Developer's GitHub account.
        raise ApiError(
            409, ErrorCode.INVALID_STATE, "This GitHub account is linked to someone else."
        )
    db.execute(
        delete(CiIdentity).where(
            CiIdentity.project_id == project_id, CiIdentity.user_id == identity.user.id
        )
    )
    db.add(CiIdentity(project_id=project_id, github_login=login, user_id=identity.user.id))
    audit(
        db,
        request,
        identity.user.id,
        "ci.identity_set",
        "project",
        project_id,
        project_id,
        {"github_login": login},
    )
    db.commit()
    return view(db, project_id)


@router.delete("/projects/{project_id}/ci/me", response_model=CiView)
def unlink_my_account(
    db: Database, identity: Authenticated, request: Request, project_id: str
) -> CiView:
    require_developer(db, identity.user, project_id)
    project_or_404(db, project_id, lock=True)
    removed = db.execute(
        delete(CiIdentity).where(
            CiIdentity.project_id == project_id, CiIdentity.user_id == identity.user.id
        )
    ).rowcount
    if removed:
        audit(
            db, request, identity.user.id, "ci.identity_removed", "project", project_id, project_id
        )
        db.commit()
    return view(db, project_id)


@router.post("/projects/{project_id}/ci/sync", response_model=CiView)
def sync_now(
    db: Database,
    identity: Authenticated,
    request: Request,
    project_id: str,
    inspector: Annotated[ApkInspector, Depends(apk_inspector)],
) -> CiView:
    require_developer(db, identity.user, project_id)
    if db.get(CiSource, project_id) is None:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Connect a GitHub repository first.")
    # A manual sync retries rejected runs, e.g. after linking the GitHub account.
    sync_project(db, request.app.state.settings, project_id, inspector, retry_rejected=True)
    db.commit()
    return view(db, project_id)
