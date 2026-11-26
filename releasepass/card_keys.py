"""Server-authoritative signing-key lifetime; expiry never deletes historical keys."""
import uuid

from fastapi import HTTPException

from .store import now

DAY = 86400
DEFAULT_VALIDITY_DAYS = 365
WARNING_DAYS = 30


def key_state(row, timestamp=None):
    timestamp = now() if timestamp is None else timestamp
    if row['status'] != 'ACTIVE':
        return 'REVOKED'
    if row['key_expired_at'] is not None or row['key_expires_at'] <= timestamp:
        return 'EXPIRED'
    return 'EXPIRING' if row['key_expires_at'] - timestamp <= WARNING_DAYS * DAY else 'VALID'


def public_lifetime(row):
    timestamp = now()
    status = key_state(row, timestamp)
    return {
        'key_expires_at': row['key_expires_at'], 'key_expired_at': row['key_expired_at'],
        'key_status': status, 'key_warning': status in ('EXPIRING', 'EXPIRED'),
        'key_days_remaining': max(0, (row['key_expires_at'] - timestamp + DAY - 1) // DAY),
        'replacement_required': status in ('EXPIRED', 'REVOKED'),
        'key_activated_at': row['key_activated_at'], 'key_validity_days': row['key_validity_days'],
    }


def require_usable_key(row):
    status = key_state(row)
    if status == 'REVOKED':
        raise HTTPException(409, detail={'code': 'CARD_REVOKED'})
    if status == 'EXPIRED':
        raise HTTPException(409, detail={'code': 'CARD_KEY_EXPIRED', 'key_expires_at': row['key_expires_at']})


def expire_due_keys(store):
    """Latch observed expiry and invalidate unused authority atomically, once per card.

    Called on authenticated backend/runner traffic. Route guards also check the
    deadline directly, so enforcement never depends on a scheduled worker.
    STARTED/UNKNOWN jobs remain available for evidence and reconciliation.
    """
    timestamp = now()
    with store.connect(write=True) as db:
        cards = db.execute("SELECT id,key_expires_at FROM cards WHERE status='ACTIVE' AND key_expired_at IS NULL AND key_expires_at<=?",
                           (timestamp,)).fetchall()
        for card in cards:
            card_id = card['id']
            db.execute('UPDATE cards SET key_expired_at=? WHERE id=?', (timestamp, card_id))
            db.execute('DELETE FROM card_sessions WHERE card_id=?', (card_id,))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
            db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
            db.execute("UPDATE approvals SET status='REVOKED' WHERE card_id=? AND status='ISSUED'", (card_id,))
            db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='CARD_KEY_EXPIRED' WHERE status='PREPARED' AND approval_id IN (SELECT id FROM approvals WHERE card_id=?)",
                       (timestamp, card_id))
            store.audit(db, None, 'CARD_KEY_EXPIRED', card_id,
                        {'key_expires_at': card['key_expires_at']}, str(uuid.uuid4()))
