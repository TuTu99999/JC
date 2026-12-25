from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event
from typing import Annotated
from uuid import UUID

import pytest
from cryptography.exceptions import InvalidTag
from fastapi import Depends, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse, Response

from app.config import Settings
from app.main import create_app
from app.models.foundation import AuditEvent, IdempotencyRecord
from app.services.audit import read_audit_payload, record_audit
from app.services.idempotency import Idempotency, require_idempotency
from app.services.maintenance import set_maintenance

HEADERS = {"Idempotency-Key": "test-key-123", "X-Correlation-ID": "trace-123"}


class Payload(BaseModel):
    amount: int


@pytest.fixture
def api(database: tuple[Settings, Engine]) -> Iterator[tuple[TestClient, Event, Event]]:
    settings, _ = database
    app = create_app(settings)
    entered = Event()
    release = Event()

    @app.post("/test/mutation/{entity_id}")
    async def mutate(
        request: Request,
        entity_id: str,
        payload: Payload,
        idem: Annotated[Idempotency, Depends(require_idempotency)],
    ) -> Response:
        def operation() -> Response:
            record_audit(
                idem.session,
                settings.audit_key_bytes,
                actor="user:test",
                action="test.mutate",
                entity_type="test",
                entity_id=entity_id,
                correlation_id=request.state.correlation_id,
                payload={"amount": payload.amount, "marker": "encrypted-marker"},
            )
            if payload.amount == 99:
                entered.set()
                assert release.wait(10)
            if payload.amount == 98:
                idem.session.flush()
                raise RuntimeError("sensitive request data")
            return JSONResponse(
                {"amount": payload.amount}, status_code=201, headers={"Location": "/test/object"}
            )

        from starlette.concurrency import run_in_threadpool

        return await run_in_threadpool(
            idem.execute, "user:test", sha256(await request.body()).digest(), operation
        )

    with TestClient(app) as client:
        yield client, entered, release


def test_correlation_and_http_error() -> None:
    app = create_app(Settings(app_env="test"))
    with TestClient(app) as client:
        health = client.get("/health", headers={"X-Correlation-ID": "client.trace"})
        assert health.json() == {"status": "ok"}
        assert health.headers["X-Correlation-ID"] == "client.trace"
        missing = client.get("/missing", headers={"X-Correlation-ID": "invalid id"})
        UUID(missing.headers["X-Correlation-ID"])
        assert missing.status_code == 404
        assert missing.json() == {
            "error": {
                "code": "NOT_FOUND",
                "message": "Not Found",
                "details": {},
                "field_errors": [],
            }
        }
        assert "VALIDATION_ERROR" in app.openapi()["components"]["schemas"]["ErrorCode"]["enum"]


def test_validation_error(api: tuple[TestClient, Event, Event]) -> None:
    client, _, _ = api
    response = client.post("/test/mutation/one", json={"amount": "sensitive"}, headers=HEADERS)
    assert response.status_code == 422
    assert response.headers["X-Correlation-ID"] == "trace-123"
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["field_errors"] == [{"field": "amount", "message": "Nhập số nguyên hợp lệ."}]
    assert "sensitive" not in response.text


@pytest.mark.parametrize("headers", [{}, {"Idempotency-Key": "short"}])
def test_idempotency_requires_valid_key(
    api: tuple[TestClient, Event, Event], headers: dict[str, str]
) -> None:
    client, _, _ = api
    response = client.post("/test/mutation/one", json={"amount": 2}, headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


def test_idempotency_replay_conflict_and_encrypted_audit(
    api: tuple[TestClient, Event, Event], database: tuple[Settings, Engine]
) -> None:
    client, _, _ = api
    settings, engine = database
    first = client.post("/test/mutation/one", json={"amount": 2}, headers=HEADERS)
    replay = client.post(
        "/test/mutation/one",
        json={"amount": 2},
        headers={**HEADERS, "X-Correlation-ID": "replay-trace"},
    )
    assert first.status_code == replay.status_code == 201
    assert first.content == replay.content
    assert first.headers["Location"] == replay.headers["Location"]
    assert replay.headers["X-Correlation-ID"] == "replay-trace"
    for path, amount in [("/test/mutation/one", 3), ("/test/mutation/two", 2)]:
        conflict = client.post(path, json={"amount": amount}, headers=HEADERS)
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"

    with Session(engine) as session:
        audit = session.scalars(select(AuditEvent)).one()
        record = session.scalars(select(IdempotencyRecord)).one()
        assert audit.correlation_id == "trace-123"
        assert b"encrypted-marker" not in audit.payload
        assert b'{"amount":2}' not in record.encrypted_response
        assert read_audit_payload(audit, settings.audit_key_bytes) == {
            "amount": 2,
            "marker": "encrypted-marker",
        }
        with pytest.raises(InvalidTag):
            read_audit_payload(audit, bytes(32))


def test_idempotency_in_progress(api: tuple[TestClient, Event, Event]) -> None:
    client, entered, release = api
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(
            client.post, "/test/mutation/one", json={"amount": 99}, headers=HEADERS
        )
        try:
            assert entered.wait(5)
            duplicate = client.post("/test/mutation/one", json={"amount": 99}, headers=HEADERS)
            assert duplicate.status_code == 409
            assert duplicate.json()["error"]["code"] == "IDEMPOTENCY_IN_PROGRESS"
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 201


def test_failed_mutation_rolls_back(
    api: tuple[TestClient, Event, Event], database: tuple[Settings, Engine]
) -> None:
    client, _, _ = api
    _, engine = database
    failed = client.post("/test/mutation/one", json={"amount": 98}, headers=HEADERS)
    assert failed.status_code == 500
    assert failed.headers["X-Correlation-ID"] == "trace-123"
    assert "sensitive" not in failed.text
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 0
        assert session.scalar(select(func.count()).select_from(IdempotencyRecord)) == 0
    assert client.post("/test/mutation/one", json={"amount": 2}, headers=HEADERS).status_code == 201


def test_maintenance(
    api: tuple[TestClient, Event, Event], database: tuple[Settings, Engine]
) -> None:
    client, _, _ = api
    _, engine = database
    with Session(engine) as session, session.begin():
        set_maintenance(session, True)
    blocked = client.post("/test/mutation/one", json={"amount": 2}, headers=HEADERS)
    assert blocked.status_code == 503
    assert blocked.headers["X-Correlation-ID"] == "trace-123"
    assert blocked.headers["Retry-After"] == "60"
    assert blocked.json()["error"]["code"] == "BACKUP_IN_PROGRESS"
    assert client.get("/health").status_code == 200
    with Session(engine) as session, session.begin():
        set_maintenance(session, False)
    assert client.post("/test/mutation/one", json={"amount": 2}, headers=HEADERS).status_code == 201
