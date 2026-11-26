"""Automatic, PIN-authorized on-card key rollover and historical public keys."""
import hashlib
import secrets
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import protocol as wire
from .card_keys import DAY, key_state
from .store import now


class RotationProof(BaseModel):
    model_config = {'extra': 'forbid'}
    ticket_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){1,256}$')
    public_key_hex: str = Field(pattern=r'^04[0-9a-fA-F]{128}$')
    old_signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')
    new_signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')


class RotationPolicy(BaseModel):
    model_config = {'extra': 'forbid'}
    key_validity_days: int = Field(ge=1, le=365)


def install_rotation_routes(app, store, signing_key, current, admin, public_card, invalidate, approver):
    def fail(code, status=409):
        raise HTTPException(status, detail={'code': code})

    def owned(db, card_id, user):
        card = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        if not card:
            fail('CARD_NOT_FOUND', 404)
        if card['user_id'] != user['id']:
            fail('CARD_OWNER_MISMATCH', 403)
        if card['status'] != 'ACTIVE':
            fail('CARD_REVOKED')
        if not approver(db, user['id']):
            fail('FORBIDDEN', 403)
        return card

    @app.post('/cards/{card_id}/rotation-policy')
    def policy(card_id: str, body: RotationPolicy, request: Request, user=Depends(admin)):
        with store.connect(write=True) as db:
            card = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
            if not card:
                fail('CARD_NOT_FOUND', 404)
            # Policy may shorten the current deadline, never extend an already issued key.
            expires = min(card['key_expires_at'], card['key_activated_at'] + body.key_validity_days * DAY)
            db.execute('UPDATE cards SET key_validity_days=?,key_expires_at=? WHERE id=?', (body.key_validity_days, expires, card_id))
            db.execute('UPDATE card_key_history SET expires_at=? WHERE card_id=? AND key_version=?', (expires,card_id,card['key_version']))
            store.audit(db,user['id'],'KEY_ROTATION_POLICY_CHANGED',card_id,body.model_dump(),request.state.correlation_id)
            return public_card(db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone())

    @app.post('/cards/{card_id}/key-rotations')
    def prepare(card_id: str, request: Request, user=Depends(current)):
        with store.connect(write=True) as db:
            card = owned(db, card_id, user)
            pending = db.execute("SELECT * FROM key_rotations WHERE card_id=? AND status='PENDING'", (card_id,)).fetchone()
            if pending is None:
                if key_state(card) != 'EXPIRED':
                    return {'rotation_required': False, 'card': public_card(card)}
                maximum = db.execute('SELECT MAX(version) FROM (SELECT key_version AS version FROM cards WHERE user_id=? UNION ALL SELECT key_version FROM enrollments WHERE user_id=? UNION ALL SELECT r.new_version FROM key_rotations r JOIN cards c ON c.id=r.card_id WHERE c.user_id=?)',
                                     (user['id'],user['id'],user['id'])).fetchone()[0]
                if maximum >= 65535:
                    fail('KEY_VERSION_EXHAUSTED')
                rotation_id = str(uuid.uuid4())
                ticket = wire.rotation_ticket(rotation_id, card_id, user['id'], card['key_version'], maximum+1, bytes(card['public_key']), secrets.token_bytes(32))
                db.execute("INSERT INTO key_rotations(id,card_id,old_version,new_version,ticket,status,created_at) VALUES(?,?,?,?,?,'PENDING',?)",
                           (rotation_id,card_id,card['key_version'],maximum+1,ticket,now()))
                store.audit(db,user['id'],'KEY_ROTATION_REQUESTED',card_id,{'rotation_id':rotation_id,'old_version':card['key_version'],'new_version':maximum+1},request.state.correlation_id)
                pending = db.execute('SELECT * FROM key_rotations WHERE id=?', (rotation_id,)).fetchone()
            ticket = bytes(pending['ticket'])
            return {'rotation_required': True, 'id': pending['id'], 'old_version': pending['old_version'],
                    'new_version': pending['new_version'], 'ticket_hex': ticket.hex(),
                    'signature_hex': signing_key.sign(ticket,ec.ECDSA(hashes.SHA256())).hex()}

    @app.post('/cards/{card_id}/key-rotations/{rotation_id}/complete')
    def complete(card_id: str, rotation_id: str, body: RotationProof, request: Request, user=Depends(current)):
        with store.connect(write=True) as db:
            card = owned(db, card_id, user)
            row = db.execute('SELECT * FROM key_rotations WHERE id=? AND card_id=?', (rotation_id,card_id)).fetchone()
            if not row or bytes(row['ticket']).hex() != body.ticket_hex.lower():
                fail('ROTATION_MISMATCH')
            point = bytes.fromhex(body.public_key_hex)
            old_signature = bytes.fromhex(body.old_signature_hex)
            new_signature = bytes.fromhex(body.new_signature_hex)
            ticket = bytes(row['ticket'])
            previous = db.execute('SELECT * FROM card_key_history WHERE card_id=? AND key_version=?', (card_id,row['old_version'])).fetchone()
            try:
                wire.verify(bytes(previous['public_key']), old_signature, wire.ROTATE_OLD_DOMAIN + ticket + point)
                wire.verify(point, new_signature, wire.ROTATE_NEW_DOMAIN + ticket + point)
            except (ValueError,InvalidSignature):
                fail('SIGNATURE_INVALID',400)
            if row['status'] == 'COMPLETED':
                if bytes(row['public_key']) != point:
                    fail('IDEMPOTENCY_CONFLICT')
                return {'rotated':True,'rotation_id':rotation_id,'card':public_card(card)}
            if card['key_version'] != row['old_version'] or point == bytes(card['public_key']):
                fail('ROTATION_MISMATCH')
            if db.execute('SELECT 1 FROM card_key_history WHERE public_key=?', (point,)).fetchone():
                fail('KEY_ALREADY_REGISTERED')
            activated = now()
            expires = activated + card['key_validity_days'] * DAY
            fingerprint = hashlib.sha256(point).hexdigest()
            invalidate(db,card_id)
            db.execute('UPDATE card_key_history SET retired_at=? WHERE card_id=? AND key_version=?', (activated,card_id,row['old_version']))
            db.execute('INSERT INTO card_key_history VALUES(?,?,?,?,?,?,NULL)', (card_id,row['new_version'],point,fingerprint,activated,expires))
            db.execute('UPDATE cards SET key_version=?,public_key=?,fingerprint=?,key_activated_at=?,key_expires_at=?,key_expired_at=NULL WHERE id=?',
                       (row['new_version'],point,fingerprint,activated,expires,card_id))
            db.execute("UPDATE key_rotations SET status='COMPLETED',completed_at=?,public_key=?,old_signature=?,new_signature=? WHERE id=?", (activated,point,old_signature,new_signature,rotation_id))
            store.audit(db,user['id'],'CARD_KEY_ROTATED',card_id,{'rotation_id':rotation_id,'old_version':row['old_version'],'new_version':row['new_version'],'key_expires_at':expires},request.state.correlation_id)
            return {'rotated':True,'rotation_id':rotation_id,'card':public_card(db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone())}

    @app.get('/cards/{card_id}/keys')
    def history(card_id: str,user=Depends(current)):
        with store.connect() as db:
            card = db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
            if not card:
                fail('CARD_NOT_FOUND',404)
            if not user['is_admin'] and card['user_id'] != user['id']:
                fail('FORBIDDEN',403)
            return [{name:row[name] for name in row.keys() if name!='public_key'} | {'public_key_hex': bytes(row['public_key']).hex()} for row in db.execute(
                'SELECT card_id,key_version,public_key,fingerprint,activated_at,expires_at,retired_at FROM card_key_history WHERE card_id=? ORDER BY key_version',(card_id,))]
