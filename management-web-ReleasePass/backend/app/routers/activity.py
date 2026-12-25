"""One paged release history for Approvers."""

import csv
from io import StringIO
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, literal, select, union_all

from app.errors import ApiError, ErrorCode
from app.models.accounts import Membership, Project, Role
from app.models.approvals import Approval, ApprovalStatus, Revocation
from app.models.inventory import Artifact
from app.models.quota import QuotaTransaction, TransactionStatus
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest
from app.schemas.quota import TransactionView
from app.security.policy import is_approver
from app.security.tokens import Authenticated, Database

router = APIRouter()
Kind = Literal["SIGNING", "DEPLOYMENT"]


class ActivityView(BaseModel):
    id: str
    occurred_at: int
    kind: Kind
    action: str
    status: ApprovalStatus | DeploymentStatus | TransactionStatus
    project_id: str | None
    project_name: str | None
    request_id: str | None
    request_reason: str | None
    package_name: str | None
    version_name: str | None
    deployment_id: str | None
    transaction: TransactionView | None = None


class ActivityPage(BaseModel):
    items: list[ActivityView]
    total: int
    offset: int
    limit: int


class ActivityFilters(BaseModel):
    kind: Kind | None = None
    project_id: str | None = None
    from_time: int | None = Field(default=None, ge=0)
    to_time: int | None = Field(default=None, ge=0)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=10, ge=1, le=100)


@router.get("/me/activity")
def activity(
    db: Database, identity: Authenticated, filters: Annotated[ActivityFilters, Query()]
) -> ActivityPage:
    if not is_approver(db, identity.user):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Approver history requires an Approver role.")
    if (
        filters.from_time is not None
        and filters.to_time is not None
        and filters.from_time > filters.to_time
    ):
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid history date range.")
    projects = select(Membership.project_id).where(
        Membership.user_id == identity.user.id, Membership.role == Role.APPROVER
    )
    if filters.project_id is not None:
        if db.scalar(projects.where(Membership.project_id == filters.project_id)) is None:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Project is outside Approver access.")
        projects = projects.where(Membership.project_id == filters.project_id)
    release = ReleaseRequest

    def event(
        event_id: Any,
        at: Any,
        kind: str,
        action: Any,
        status: Any,
        project: Any,
        request: Any,
        deployment: Any = None,
        transaction: Any = None,
    ) -> Any:
        return select(
            event_id.label("id"),
            at.label("occurred_at"),
            literal(kind).label("kind"),
            cast(action, String).label("action"),
            cast(status, String).label("status"),
            cast(project, String).label("project_id"),
            cast(request, String).label("request_id"),
            cast(deployment if deployment is not None else literal(None), String).label(
                "deployment_id"
            ),
            cast(transaction if transaction is not None else literal(None), String).label(
                "transaction_id"
            ),
        )

    branches = [
        event(
            literal("approval:") + Approval.id,
            Approval.issued_at,
            "SIGNING",
            literal("APPROVED"),
            Approval.status,
            release.project_id,
            release.id,
        )
        .select_from(Approval)
        .join(release, release.id == Approval.request_id)
        .where(release.project_id.in_(projects)),
        event(
            literal("revocation:") + Revocation.id,
            Revocation.created_at,
            "SIGNING",
            literal("REVOKED"),
            literal("REVOKED"),
            release.project_id,
            release.id,
        )
        .select_from(Revocation)
        .join(Approval, Approval.id == Revocation.approval_id)
        .join(release, release.id == Approval.request_id)
        .where(release.project_id.in_(projects)),
    ]
    for column, stage in (
        (Deployment.prepared_at, "PREPARED"),
        (Deployment.started_at, "STARTED"),
        (Deployment.finished_at, "FINISHED"),
    ):
        branches.append(
            event(
                literal(stage + ":") + Deployment.id,
                column,
                "DEPLOYMENT",
                literal(stage + "_") + cast(release.action, String),
                Deployment.status,
                release.project_id,
                release.id,
                Deployment.id,
            )
            .select_from(Deployment)
            .join(release, release.id == Deployment.request_id)
            .where(
                release.project_id.in_(projects),
                column.is_not(None),
                Deployment.archived_at.is_(None),
            )
        )
    events = union_all(*branches).subquery()
    query = select(events)
    if filters.kind:
        query = query.where(events.c.kind == filters.kind)
    if filters.from_time is not None:
        query = query.where(events.c.occurred_at >= filters.from_time)
    if filters.to_time is not None:
        query = query.where(events.c.occurred_at < filters.to_time)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = (
        db.execute(
            query.order_by(events.c.occurred_at.desc(), events.c.id.desc())
            .offset(filters.offset)
            .limit(filters.limit)
        )
        .mappings()
        .all()
    )
    requests = {
        r.id: r
        for r in db.scalars(
            select(release).where(
                release.id.in_([r["request_id"] for r in rows if r["request_id"]])
            )
        )
    }
    artifacts = {
        a.id: a
        for a in db.scalars(
            select(Artifact).where(Artifact.id.in_([r.artifact_id for r in requests.values()]))
        )
    }
    names = {
        row.id: row.name
        for row in db.execute(select(Project.id, Project.name).where(Project.id.in_(projects)))
    }
    transactions = {
        t.transaction_id: t
        for t in db.scalars(
            select(QuotaTransaction).where(
                QuotaTransaction.transaction_id.in_(
                    [r["transaction_id"] for r in rows if r["transaction_id"]]
                )
            )
        )
    }
    items = []
    for row in rows:
        request = requests.get(row["request_id"])
        artifact = artifacts.get(request.artifact_id) if request else None
        transaction = transactions.get(row["transaction_id"])
        items.append(
            ActivityView(
                **{key: value for key, value in row.items() if key != "transaction_id"},
                project_name=names.get(row["project_id"]),
                request_reason=request.reason if request else None,
                package_name=artifact.package_name if artifact else None,
                version_name=artifact.version_name if artifact else None,
                transaction=TransactionView.model_validate(transaction) if transaction else None,
            )
        )
    return ActivityPage(items=items, total=total, offset=filters.offset, limit=filters.limit)


@router.get("/me/activity.csv")
def activity_csv(
    db: Database, identity: Authenticated, filters: Annotated[ActivityFilters, Query()]
) -> Response:
    output = StringIO(newline="")
    writer = csv.writer(output)
    fields = (
        "id",
        "occurred_at",
        "kind",
        "action",
        "status",
        "project_name",
        "request_id",
        "request_reason",
        "package_name",
        "version_name",
        "deployment_id",
    )
    writer.writerow(fields)
    offset = 0
    while True:
        page = activity(db, identity, filters.model_copy(update={"offset": offset, "limit": 100}))
        for item in page.items:
            values = item.model_dump()
            # User-entered project/reason fields must not become spreadsheet formulas.
            writer.writerow(
                [
                    (
                        "'" + value
                        if isinstance(value, str)
                        and value.lstrip().startswith(("=", "+", "-", "@"))
                        else value
                    )
                    for value in (values[field] for field in fields)
                ]
            )
        offset += len(page.items)
        if not page.items or offset >= page.total:
            break
    return Response(
        "\ufeff" + output.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="releasepass-activity.csv"',
            "Cache-Control": "no-store",
        },
    )
