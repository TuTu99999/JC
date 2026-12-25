from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Device
from app.models.releases import Deployment, DeploymentStatus


def current_deployment(db: Session, device_id: str) -> Deployment | None:
    device = db.get(Device, device_id)
    if device is not None and device.current_deployment_id is not None:
        return db.get(Deployment, device.current_deployment_id)
    return db.scalar(
        select(Deployment)
        .where(
            Deployment.device_id == device_id,
            Deployment.status == DeploymentStatus.SUCCEEDED,
        )
        .order_by(Deployment.finished_at.desc(), Deployment.id.desc())
        .limit(1)
    )
