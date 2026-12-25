from time import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.accounts import User
from app.models.notifications import Notification


def notify(db: Session, user_id: str, title: str, message: str, href: str) -> None:
    db.add(
        Notification(
            user_id=user_id, title=title, message=message, href=href, created_at=int(time())
        )
    )


def notify_admins(db: Session, title: str, message: str, href: str) -> None:
    for user_id in db.scalars(
        select(User.id).where(
            User.is_admin.is_(True), User.active.is_(True), User.archived_at.is_(None)
        )
    ):
        notify(db, user_id, title, message, href)
