from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.foundation import MaintenanceState


@contextmanager
def allow_mutation(engine: Engine) -> Iterator[None]:
    with Session(engine) as session, session.begin():
        state = session.scalars(select(MaintenanceState).with_for_update(read=True)).one()
        if state.enabled:
            raise ApiError(
                503,
                ErrorCode.BACKUP_IN_PROGRESS,
                "Backup in progress.",
                headers={"Retry-After": "60"},
            )
        yield


def set_maintenance(session: Session, enabled: bool) -> None:
    state = session.scalars(select(MaintenanceState).with_for_update()).one()
    state.enabled = enabled
