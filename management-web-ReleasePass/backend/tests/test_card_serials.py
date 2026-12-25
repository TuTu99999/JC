from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import insert, select
from tools.card_identifiers import canonical_card_id

from app.card_wire import protocol
from app.errors import ApiError
from app.models.card_serials import (
    YEAR_CAPACITY,
    CardSerialCounter,
    allocate_card_id,
    card_serial,
    new_card_id,
)


def test_serial_format_boundaries_and_legacy_wire():
    assert card_serial(2026, 1) == "RP-2026A-0001"
    assert card_serial(2026, 9999) == "RP-2026A-9999"
    assert card_serial(2026, 10000) == "RP-2026B-0001"
    assert card_serial(2026, 259974) == "RP-2026Z-9999"
    for value in ("RP-2026A-0001", "92c3686f-78f4-41d3-ae56-63d332091ee3"):
        encoded = protocol.card_uid(value)
        assert len(encoded) == 16
        assert protocol.decode_card_id(encoded) == value
        assert canonical_card_id(value) == value
    assert protocol.card_uid("RP-2026A-0001") == b"RP-2026A-0001\0\0\0"
    legacy = UUID("92c3686f-78f4-41d3-ae56-63d332091ee3")
    assert protocol.card_uid(str(legacy)) == legacy.bytes
    for invalid in ("RP-2026A-0000", "RP-2026a-0001", "../RP-2026A-0001", "RP-2026A-10000"):
        with pytest.raises(ValueError):
            protocol.card_uid(invalid)
        with pytest.raises(ValueError):
            canonical_card_id(invalid)
    with pytest.raises(ValueError):
        card_serial(2026, 259975)


def test_concurrent_first_issuance_is_unique_and_rollback_is_transactional(database):
    _, engine = database

    def allocate(_):
        with engine.begin() as connection:
            return new_card_id(SimpleNamespace(connection=connection))

    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(allocate, range(20)))
    year = datetime.now(timezone(timedelta(hours=7))).year
    assert sorted(values) == [card_serial(year, n) for n in range(1, 21)]
    with engine.connect() as connection:
        transaction = connection.begin()
        assert new_card_id(SimpleNamespace(connection=connection)) == card_serial(year, 21)
        transaction.rollback()
    assert allocate(None) == card_serial(year, 21)
    with engine.connect() as connection:
        assert connection.execute(select(CardSerialCounter.last_number)).scalar_one() == 21


def test_wire_copies_encode_the_same_serial_and_tickets():
    # Both the workstation bridge and server must sign the exact same bytes.
    import importlib.util
    import os
    from pathlib import Path

    root = Path(os.environ.get("RELEASEPASS_CARD_ROOT", Path(__file__).resolve().parents[3]))
    path = root / "releasepass/protocol.py"
    if not path.exists():
        pytest.skip("Workstation wire source not present")
    spec = importlib.util.spec_from_file_location("workstation_wire", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    value = "RP-2026B-0001"
    assert module.card_uid(value) == protocol.card_uid(value)
    assert module.decode_card_id(protocol.card_uid(value)) == value


def test_batch_rollover_new_year_and_capacity_exhaustion(database):
    _, engine = database
    with engine.begin() as connection:
        connection.execute(insert(CardSerialCounter).values(year=2026, last_number=9999))
        assert allocate_card_id(connection, year=2026) == "RP-2026B-0001"
        assert allocate_card_id(connection, year=2027) == "RP-2027A-0001"
        connection.execute(
            CardSerialCounter.__table__.update()
            .where(CardSerialCounter.year == 2026)
            .values(last_number=YEAR_CAPACITY)
        )
        with pytest.raises(ApiError) as error:
            allocate_card_id(connection, year=2026)
        assert error.value.status == 409
        # Exhaustion never wraps, resets or prevents the next year's issuance.
        assert allocate_card_id(connection, year=2027) == "RP-2027A-0002"
