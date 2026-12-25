from time import time
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from app.errors import ApiError, ErrorCode
from app.models.notifications import Notification
from app.security.tokens import Authenticated, Database
from app.services.accounts import audit

router = APIRouter()


class NotificationView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    message: str
    href: str
    created_at: int
    read_at: int | None


class NotificationPage(BaseModel):
    items: list[NotificationView]
    unread_count: int
    has_more: bool


@router.get("/notifications")
def notifications(
    db: Database, identity: Authenticated, offset: Annotated[int, Query(ge=0)] = 0
) -> NotificationPage:
    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == identity.user.id)
            .order_by(Notification.created_at.desc(), Notification.id.desc())
            .offset(offset)
            .limit(11)
        )
    )
    unread = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == identity.user.id, Notification.read_at.is_(None))
        )
        or 0
    )
    return NotificationPage(
        items=[NotificationView.model_validate(row) for row in rows[:10]],
        unread_count=unread,
        has_more=len(rows) > 10,
    )


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_notification(
    db: Database, identity: Authenticated, request: Request, notification_id: str
) -> Response:
    row = db.scalar(
        select(Notification)
        .where(Notification.id == notification_id, Notification.user_id == identity.user.id)
        .with_for_update()
    )
    if row is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Notification not found.")
    if row.read_at is None:
        row.read_at = int(time())
        audit(db, request, identity.user.id, "notification.read", "notification", row.id)
    db.commit()
    return Response(status_code=204)
