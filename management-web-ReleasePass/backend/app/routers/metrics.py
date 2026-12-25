"""Release metrics (deployment frequency, approval wait, failure rate, time to restore)."""

from time import time
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest, RequestEvent
from app.routers.accounts import project_or_404
from app.security.policy import require_project_read
from app.security.tokens import Authenticated, Database
from app.services.release_metrics import Event, Finished, compute

router = APIRouter()


class MetricWeek(BaseModel):
    start: int
    deployments: int
    failed: int
    failure_rate: float | None
    approvals: int
    approval_wait_median: float | None
    recoveries: int
    recovery_median: float | None


class MetricSummary(BaseModel):
    deployments: int
    per_week: float
    failed: int
    failure_rate: float | None
    approvals: int
    approval_wait_median: float | None
    recoveries: int
    recovery_median: float | None
    unrecovered: int


class ReleaseMetrics(BaseModel):
    weeks: list[MetricWeek]
    summary: MetricSummary


@router.get("/projects/{project_id}/release-metrics", response_model=ReleaseMetrics)
def release_metrics(
    db: Database,
    identity: Authenticated,
    project_id: str,
    weeks: Annotated[int, Query(ge=4, le=52)] = 12,
) -> dict:
    require_project_read(db, identity.user, project_id)
    project_or_404(db, project_id)
    finished_at = func.coalesce(
        Deployment.finished_at, Deployment.started_at, Deployment.prepared_at
    )
    deployments = [
        Finished(device_id=device, status=status.value, at=at)
        for device, status, at in db.execute(
            select(Deployment.device_id, Deployment.status, finished_at)
            .join(ReleaseRequest, ReleaseRequest.id == Deployment.request_id)
            .where(
                ReleaseRequest.project_id == project_id,
                Deployment.status.in_(
                    [DeploymentStatus.SUCCEEDED, DeploymentStatus.FAILED, DeploymentStatus.UNKNOWN]
                ),
            )
        )
    ]
    events = [
        Event(request_id=request, status=status.value, at=at)
        for request, status, at in db.execute(
            select(RequestEvent.request_id, RequestEvent.status, RequestEvent.created_at)
            .join(ReleaseRequest, ReleaseRequest.id == RequestEvent.request_id)
            .where(ReleaseRequest.project_id == project_id)
        )
    ]
    return compute(deployments, events, int(time()), weeks)
