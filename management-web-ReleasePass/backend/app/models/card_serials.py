"""Automatic, transactional serial allocation for newly issued cards."""

from datetime import datetime, timedelta, timezone
from typing import cast

from sqlalchemy import CheckConstraint, Connection, Table
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine.default import DefaultExecutionContext
from sqlalchemy.orm import Mapped, mapped_column

from app.errors import ApiError, ErrorCode
from app.models.foundation import Base

BATCH_SIZE = 9999
YEAR_CAPACITY = 26 * BATCH_SIZE


class CardSerialCounter(Base):
    __tablename__ = "card_serial_counters"
    __table_args__ = (CheckConstraint("last_number BETWEEN 1 AND 259974"),)

    year: Mapped[int] = mapped_column(primary_key=True)
    last_number: Mapped[int]


def card_serial(year: int, number: int) -> str:
    if not 1000 <= year <= 9999 or not 1 <= number <= YEAR_CAPACITY:
        raise ValueError("Invalid card serial range")
    batch, offset = divmod(number - 1, BATCH_SIZE)
    return f"RP-{year}{chr(65 + batch)}-{offset + 1:04d}"


def allocate_card_id(connection: Connection, *, year: int | None = None) -> str:
    year = year if year is not None else datetime.now(timezone(timedelta(hours=7))).year
    counter = cast(Table, CardSerialCounter.__table__)
    # PostgreSQL locks the annual row during this upsert, including first issuance.
    statement = insert(counter).values(year=year, last_number=1)
    allocation = statement.on_conflict_do_update(
        index_elements=[counter.c.year],
        set_={"last_number": counter.c.last_number + 1},
        where=counter.c.last_number < YEAR_CAPACITY,
    ).returning(counter.c.last_number)
    number = connection.execute(allocation).scalar_one_or_none()
    if number is None:
        raise ApiError(
            409, ErrorCode.INVALID_STATE, "Card serial capacity exhausted for this year."
        )
    return card_serial(year, number)


def new_card_id(context: DefaultExecutionContext) -> str:
    return allocate_card_id(context.connection)
