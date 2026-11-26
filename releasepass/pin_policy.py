"""PIN age policy and signed on-card change evidence. Backend never receives a PIN."""
import secrets
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import protocol as wire
from .card_keys import DAY, require_usable_key
from .store import now

DEFAULT_PIN_DAYS = 180
PIN_WARNING_DAYS = 14


def pin_status(card, timestamp=None):
    timestamp = now() if timestamp is None else timestamp
    if card['pin_expired_at'] is not None or card['pin_expires_at'] <= timestamp:
        return 'EXPIRED'
    if card['pin_expires_at'] - timestamp <= PIN_WARNING_DAYS * DAY:
        return 'EXPIRING'
    return 'VALID'


def public_pin_policy(card):
    timestamp = now()
    status = pin_status(card, timestamp)
    return {
        'pin_validity_days': card['pin_validity_days'], 'pin_changed_at': card['pin_changed_at'],
        'pin_expires_at': card['pin_expires_at'], 'pin_generation': card['pin_generation'],
        'pin_status': status, 'pin_change_required': status == 'EXPIRED',
        'pin_warning': status != 'VALID',
        'pin_days_remaining': max(0, (card['pin_expires_at'] - timestamp + DAY - 1) // DAY),
    }


def require_current_pin(card):
    if pin_status(card) == 'EXPIRED':
        raise HTTPException(409, detail={'code': 'PIN_CHANGE_REQUIRED', 'pin_expires_at': card['pin_expires_at']})


def expire_due_pins(store):
    timestamp = now()
    with store.connect(write=True) as db:
        cards = db.execute("SELECT id,pin_expires_at FROM cards WHERE status='ACTIVE' AND pin_expired_at IS NULL AND pin_expires_at<=?", (timestamp,)).fetchall()
        for card in cards:
            card_id = card['id']
            db.execute('UPDATE cards SET pin_expired_at=? WHERE id=?', (timestamp, card_id))
            db.execute('DELETE FROM card_sessions WHERE card_id=?', (card_id,))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
            db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
            db.execute("UPDATE approvals SET status='REVOKED' WHERE card_id=? AND status='ISSUED'", (card_id,))
            db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='PIN_CHANGE_REQUIRED' WHERE status='PREPARED' AND approval_id IN (SELECT id FROM approvals WHERE card_id=?)", (timestamp, card_id))
            store.audit(db, None, 'CARD_PIN_EXPIRED', card_id, {'pin_expires_at': card['pin_expires_at']}, str(uuid.uuid4()))


class PinPolicy(BaseModel):
    model_config = {'extra': 'forbid'}
    pin_validity_days: int = Field(ge=1, le=365)


class PinStateProof(BaseModel):
    model_config = {'extra': 'forbid'}
    generation: int = Field(ge=0, le=0xffffffff)
    signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')


def install_pin_routes(app, store, signing_key, current, admin, public_card, approver):
    def owned_card(db, card_id, user):
        card = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        if not card:
            raise HTTPException(404, detail={'code': 'CARD_NOT_FOUND'})
        if card['user_id'] != user['id'] or not approver(db, user['id']):
            raise HTTPException(403, detail={'code': 'FORBIDDEN'})
        require_usable_key(card)
        return card

    @app.post('/cards/{card_id}/pin-policy')
    def update_policy(card_id: str, body: PinPolicy, request: Request, user=Depends(admin)):
        with store.connect(write=True) as db:
            card = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
            if not card:
                raise HTTPException(404, detail={'code': 'CARD_NOT_FOUND'})
            # Increasing a cycle applies to the next PIN. It cannot revive an overdue PIN.
            expires = min(card['pin_expires_at'], card['pin_changed_at'] + body.pin_validity_days * DAY)
            db.execute('UPDATE cards SET pin_validity_days=?,pin_expires_at=? WHERE id=?', (body.pin_validity_days, expires, card_id))
            store.audit(db, user['id'], 'PIN_POLICY_CHANGED', card_id, body.model_dump(), request.state.correlation_id)
        expire_due_pins(store)
        with store.connect() as db:
            return public_card(db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone())

    @app.get('/cards/pin-notices')
    def notices(user=Depends(current)):
        with store.connect() as db:
            rows = db.execute("SELECT * FROM cards WHERE status='ACTIVE' AND (pin_expires_at<=? OR pin_expired_at IS NOT NULL)" +
                              ('' if user['is_admin'] else ' AND user_id=?') + ' ORDER BY pin_expires_at',
                              (now() + PIN_WARNING_DAYS * DAY,) + (() if user['is_admin'] else (user['id'],)))
            return [public_card(card) for card in rows]

    @app.post('/cards/{card_id}/pin-state-challenges')
    def prepare(card_id: str, user=Depends(current)):
        with store.connect(write=True) as db:
            card = owned_card(db, card_id, user)
            challenge_id = str(uuid.uuid4())
            expires = min(now() + 300, card['key_expires_at'])
            ticket = wire.pin_state_ticket(challenge_id, card_id, user['id'], expires,
                                           secrets.token_bytes(32), bytes.fromhex(user['login_digest']))
            db.execute("INSERT INTO pin_state_challenges(id,card_id,key_version,login_digest,ticket,expires_at,status) VALUES(?,?,?,?,?,?,'PENDING')",
                       (challenge_id, card_id, card['key_version'], user['login_digest'], ticket, expires))
            return {'id': challenge_id, 'expires_at': expires, 'ticket_hex': ticket.hex(),
                    'signature_hex': signing_key.sign(ticket, ec.ECDSA(hashes.SHA256())).hex()}

    @app.post('/cards/{card_id}/pin-state-challenges/{challenge_id}/complete')
    def complete(card_id: str, challenge_id: str, body: PinStateProof, request: Request, user=Depends(current)):
        with store.connect(write=True) as db:
            card = owned_card(db, card_id, user)
            row = db.execute('SELECT * FROM pin_state_challenges WHERE id=? AND card_id=?', (challenge_id, card_id)).fetchone()
            if not row or row['login_digest'] != user['login_digest'] or row['key_version'] != card['key_version']:
                raise HTTPException(409, detail={'code': 'PIN_STATE_CHALLENGE_INVALID'})
            signature = bytes.fromhex(body.signature_hex)
            message = wire.PIN_STATE_PROOF_DOMAIN + bytes(row['ticket']) + body.generation.to_bytes(4, 'big')
            try:
                wire.verify(bytes(card['public_key']), signature, message)
            except (ValueError, InvalidSignature):
                raise HTTPException(400, detail={'code': 'SIGNATURE_INVALID'})
            if row['status'] == 'COMPLETED':
                if row['generation'] != body.generation or bytes(row['signature']) != signature:
                    raise HTTPException(409, detail={'code': 'IDEMPOTENCY_CONFLICT'})
                return public_card(card)
            if row['expires_at'] <= now():
                raise HTTPException(409, detail={'code': 'PIN_STATE_CHALLENGE_EXPIRED'})
            if body.generation < card['pin_generation']:
                raise HTTPException(409, detail={'code': 'PIN_STATE_ROLLBACK'})
            if body.generation > card['pin_generation']:
                changed = now()
                db.execute('UPDATE cards SET pin_generation=?,pin_changed_at=?,pin_expires_at=?,pin_expired_at=NULL WHERE id=?',
                           (body.generation, changed, changed + card['pin_validity_days'] * DAY, card_id))
                db.execute('DELETE FROM card_sessions WHERE card_id=?', (card_id,))
                db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
                store.audit(db, user['id'], 'CARD_PIN_CHANGED', card_id, {'generation': body.generation}, request.state.correlation_id)
            db.execute("UPDATE pin_state_challenges SET status='COMPLETED',generation=?,signature=? WHERE id=?", (body.generation, signature, challenge_id))
            return public_card(db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone())
