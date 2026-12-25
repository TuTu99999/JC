from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.main import create_app
from app.models.accounts import User
from app.models.foundation import AuditEvent
from app.services.accounts import passwords
from app.services.audit import GENESIS, chain_digest, record_audit, verify_chain


def write(db: Session, key: bytes, count: int) -> list[int]:
    for index in range(count):
        record_audit(
            db, key, actor="u1", action=f"test.{index}", entity_type="t", entity_id=str(index),
            correlation_id="c", payload={"n": index},
        )
    return list(db.scalars(select(AuditEvent.id).order_by(AuditEvent.id)))


def kinds(report: dict) -> list[tuple[str, str]]:
    return [(problem["id"], problem["kind"]) for problem in report["problems"]]


def test_chain_pinpoints_edited_and_deleted_rows(database) -> None:
    settings, engine = database
    key = settings.audit_key_bytes
    with Session(engine) as db, db.begin():
        ids = write(db, key, 5)
    with Session(engine) as db:
        rows = list(db.scalars(select(AuditEvent).order_by(AuditEvent.id)))
        assert rows[0].prev_hash == GENESIS
        assert all(b.prev_hash == a.chain_hash for a, b in zip(rows, rows[1:], strict=False))
        report = verify_chain(db, key)
        assert report["valid"] and report["total"] == 5 and report["head"] == rows[-1].chain_hash

    with engine.begin() as connection:  # someone edits one row directly in the database
        connection.execute(text(f"UPDATE audit_events SET actor = 'x' WHERE id = {ids[1]}"))
    with Session(engine) as db:
        report = verify_chain(db, key)
        assert not report["valid"] and kinds(report) == [(str(ids[1]), "MODIFIED")]

    with engine.begin() as connection:
        connection.execute(text(f"UPDATE audit_events SET actor = 'u1' WHERE id = {ids[1]}"))
        connection.execute(text("DELETE FROM audit_events WHERE id = :id"), {"id": ids[3]})
    with Session(engine) as db:
        assert kinds(verify_chain(db, key)) == [(str(ids[4]), "MISSING_BEFORE")]


def test_anchor_catches_a_rewritten_chain_and_needs_admin(database) -> None:
    settings, engine = database
    key = settings.audit_key_bytes
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash("audit-chain-test")
        db.add_all([
            User(username="admin", password_hash=hashed, is_admin=True),
            User(username="plain", password_hash=hashed),
        ])
        ids = write(db, key, 3)
    with TestClient(create_app(settings)) as client:

        def auth(username: str) -> dict[str, str]:
            body = {"username": username, "password": "audit-chain-test"}
            token = client.post("/auth/login", json=body).json()["token"]
            return {"Authorization": f"Bearer {token}"}

        admin = auth("admin")
        assert client.get("/audit-integrity", headers=auth("plain")).status_code == 403
        assert client.post("/audit-anchors", headers=auth("plain")).status_code == 403
        anchored = client.post("/audit-anchors", headers=admin)
        assert anchored.status_code == 200, anchored.text
        assert anchored.json()["valid"] and anchored.json()["anchors"] == 1

        # Edit a row and recompute every later hash: the chain is consistent again,
        # but the signed anchor no longer matches.
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE audit_events SET actor = 'x' WHERE id = :id"), {"id": ids[0]}
            )
            previous = GENESIS
            rows = connection.execute(text("SELECT * FROM audit_events ORDER BY id")).mappings()
            for row in rows.all():
                current = chain_digest(previous, row)
                connection.execute(
                    text("UPDATE audit_events SET prev_hash = :p, chain_hash = :h WHERE id = :id"),
                    {"p": previous, "h": current, "id": row["id"]},
                )
                previous = current
        report = client.get("/audit-integrity", headers=admin).json()
        assert not report["valid"]
        assert [kind for _, kind in kinds(report)] == ["ANCHOR_MISMATCH"]
        refused = client.post("/audit-anchors", headers=admin)
        assert refused.status_code == 409, refused.text

        with engine.begin() as connection:
            connection.execute(text("UPDATE audit_anchors SET signature = :s"), {"s": "0" * 64})
        report = client.get("/audit-integrity", headers=admin).json()
        assert [kind for _, kind in kinds(report)] == ["ANCHOR_FORGED"]
