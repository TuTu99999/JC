import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from typing import Any

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.models.foundation import AuditAnchor, AuditEvent
from app.security.crypto import decrypt, encrypt

GENESIS = "0" * 64
CHAIN_FIELDS = (
    "actor", "action", "entity_type", "entity_id", "project_id", "correlation_id", "created_at",
)
# One writer at a time extends the chain; shortcut: serialises audit writes, fine at this scale.
CHAIN_LOCK = 0x52504155  # "RPAU"


def _fields(event: AuditEvent) -> dict[str, Any]:
    return {name: getattr(event, name) for name in (*CHAIN_FIELDS, "payload")}


def chain_digest(previous: str, row: Mapping[str, Any]) -> str:
    """SHA-256 over the previous hash and every stored column, encrypted payload included."""
    material = json.dumps(
        ["releasepass.audit-chain.v1", previous, *(row[name] for name in CHAIN_FIELDS),
         bytes(row["payload"]).hex()],
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(material).hexdigest()


def _anchor_signature(key: bytes, event_id: int, chain_hash: str, created_at: int) -> str:
    anchor_key = hmac.new(key, b"releasepass.audit-anchor.v1", hashlib.sha256).digest()
    message = f"{event_id}:{chain_hash}:{created_at}".encode()
    return hmac.new(anchor_key, message, hashlib.sha256).hexdigest()


def _context(event: AuditEvent) -> bytes:
    return json.dumps(
        [
            "releasepass.audit.v1",
            event.actor,
            event.action,
            event.entity_type,
            event.entity_id,
            event.project_id,
            event.correlation_id,
            event.created_at,
        ]
    ).encode()


def record_audit(
    session: Session,
    key: bytes,
    *,
    actor: str,
    action: str,
    entity_type: str,
    entity_id: str,
    correlation_id: str,
    payload: Mapping[str, object],
    project_id: str | None = None,
    chain: bool = True,
) -> None:
    """Write explicitly selected business fields in the caller's transaction."""
    event = AuditEvent(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        project_id=project_id,
        correlation_id=correlation_id,
        created_at=int(time.time()),
    )
    event.payload = encrypt(key, json.dumps(dict(payload)).encode(), _context(event))
    if not chain:  # migrations before 0025 have no chain columns; 0025 backfills the chain
        session.execute(insert(AuditEvent).values(_fields(event)))
        return
    session.execute(select(func.pg_advisory_xact_lock(CHAIN_LOCK)))
    previous = session.scalar(
        select(AuditEvent.chain_hash).order_by(AuditEvent.id.desc()).limit(1)
    ) or GENESIS
    event.prev_hash = previous
    event.chain_hash = chain_digest(previous, _fields(event))
    session.add(event)
    session.flush()  # the next audit row in this transaction chains onto this one


def read_audit_payload(event: AuditEvent, key: bytes) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(decrypt(key, event.payload, _context(event)))
    return payload


def verify_chain(session: Session, key: bytes, limit: int = 50) -> dict[str, Any]:
    """Recompute the chain; report edited rows, gaps from deleted rows, and broken anchors."""
    problems: list[dict[str, Any]] = []
    stored: dict[int, str | None] = {}
    previous = GENESIS
    total = 0
    for event in session.scalars(select(AuditEvent).order_by(AuditEvent.id)).yield_per(500):
        total += 1
        stored[event.id] = event.chain_hash
        kind = None
        if event.prev_hash != previous:
            kind = "MISSING_BEFORE"  # this row was chained to a row that is gone or changed
        elif event.chain_hash != chain_digest(previous, _fields(event)):
            kind = "MODIFIED"
        if kind and len(problems) < limit:
            problems.append({"id": str(event.id), "kind": kind, "action": event.action,
                             "actor": event.actor, "created_at": event.created_at})
        # Continue from the stored hash so one edit is reported once, not for every later row.
        previous = event.chain_hash or GENESIS
    anchors = list(session.scalars(select(AuditAnchor).order_by(AuditAnchor.id)))
    for anchor in anchors:
        signed = hmac.compare_digest(
            anchor.signature,
            _anchor_signature(key, anchor.event_id, anchor.chain_hash, anchor.created_at),
        )
        kind = None
        if not signed:
            kind = "ANCHOR_FORGED"
        elif stored.get(anchor.event_id) != anchor.chain_hash:
            kind = "ANCHOR_MISMATCH"  # the chain was rewritten after this checkpoint
        if kind and len(problems) < limit:
            problems.append({"id": str(anchor.event_id), "kind": kind, "action": "audit.anchor",
                             "actor": anchor.created_by, "created_at": anchor.created_at})
    return {
        "total": total,
        "valid": not problems,
        "problems": problems,
        "head": previous if total else None,
        "anchors": len(anchors),
        "latest_anchor_at": anchors[-1].created_at if anchors else None,
    }


def create_anchor(session: Session, key: bytes, actor: str) -> AuditAnchor | None:
    session.execute(select(func.pg_advisory_xact_lock(CHAIN_LOCK)))
    head = session.execute(
        select(AuditEvent.id, AuditEvent.chain_hash).order_by(AuditEvent.id.desc()).limit(1)
    ).first()
    if head is None or head.chain_hash is None:
        return None
    created_at = int(time.time())
    anchor = AuditAnchor(event_id=head.id, chain_hash=head.chain_hash, created_by=actor,
                         created_at=created_at,
                         signature=_anchor_signature(key, head.id, head.chain_hash, created_at))
    session.add(anchor)
    return anchor
