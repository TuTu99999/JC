"""Backend-signed per-operation grants and durable, verified card receipt archives."""
import secrets
from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from . import protocol as wire
from . import card_v3
from .store import now


class GrantBody(BaseModel):
    nonce_hex: str = Field(pattern=r'^[0-9a-fA-F]{64}$')
    operation: int
    payload_sha256: str = Field(pattern=r'^[0-9a-fA-F]{64}$')
    key_version: int = Field(ge=1, le=65535)


class ArchiveBody(BaseModel):
    receipts_hex: list[str] = Field(min_length=1, max_length=32)


def install_card_controls(app, store, key, current, approver):
    def fail(code, status=400):
        raise HTTPException(status, detail={'code': code})
    def signed(ticket):
        return {'ticket_hex': ticket.hex(), 'signature_hex': key.sign(ticket, ec.ECDSA(hashes.SHA256())).hex()}
    def owned(db, card_id, user):
        card = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        if not card: fail('CARD_NOT_FOUND', 404)
        if card['user_id'] != user['id'] and not user['is_admin']: fail('FORBIDDEN', 403)
        return card

    @app.post('/cards/{card_id}/operation-grants')
    def operation_grant(card_id: str, body: GrantBody, user=Depends(current)):
        if body.operation not in card_v3.GUARDED_COMMANDS: fail('CARD_OPERATION_INVALID')
        with store.connect() as db:
            card = owned(db, card_id, user)
            if card['user_id'] != user['id'] and card['status'] == 'ACTIVE':
                fail('FORBIDDEN', 403)  # Admin may deliver revocation, not act as an active owner.
            if body.key_version != card['key_version']: fail('CARD_KEY_VERSION_MISMATCH', 409)
            from .quota import state as quota_state
            is_v3=quota_state(db,card_id) is not None
            if not is_v3 and body.operation not in wire.GUARDED_COMMANDS:fail('CARD_OPERATION_INVALID')
            flags = 1 if card['status'] == 'ACTIVE' else 0
            account = db.execute('SELECT active FROM users WHERE id=?', (card['user_id'],)).fetchone()
            if account and account['active'] and approver(db, card['user_id']): flags |= 2
            if card['pin_expires_at'] > now() and card['pin_expired_at'] is None: flags |= 4
            if is_v3:flags|=8
            info = {'card_id': card_id, 'user_id': card['user_id'], 'key_version': card['key_version']}
            ticket = wire.card_grant(info, bytes.fromhex(body.nonce_hex), body.operation, b'', now(),
                                     0 if card['key_expired_at'] is not None else card['key_expires_at'],
                                     card['pin_expires_at'], flags=flags,
                                     payload_hash=bytes.fromhex(body.payload_sha256))
        return signed(ticket)

    @app.post('/cards/{card_id}/receipt-archives')
    def archive(card_id: str, body: ArchiveBody, request: Request, user=Depends(current)):
        try:
            raws = [bytes.fromhex(value) for value in body.receipts_hex]
            if any(len(value) > 1024 for value in raws): raise ValueError()
            receipts = [wire.decode_receipt(value) for value in raws]
            counters = [int(value['sign_counter']) for value in receipts]
            if counters != sorted(set(counters)): raise ValueError()
        except (ValueError, KeyError, TypeError): fail('RECEIPT_ARCHIVE_INVALID')
        with store.connect(write=True) as db:
            card = owned(db, card_id, user)
            if card['status'] != 'ACTIVE': fail('CARD_REVOKED', 403)
            if not approver(db, card['user_id']): fail('FORBIDDEN', 403)
            for receipt, raw, counter in zip(receipts, raws, counters):
                if raw[0] in (2,3):
                    from .quota import record as record_quota
                    record_quota(db,store,card,raw)
                    descriptor = receipt.get('descriptor')
                    # Verification and quota reconciliation above include historical key/owner checks.
                else:
                    descriptor = receipt['descriptor']
                if raw[0]==1:
                    if descriptor['card_id'] != card_id or descriptor['approver_id'] != card['user_id']:
                        fail('RECEIPT_OWNER_MISMATCH')
                    history = db.execute('SELECT public_key FROM card_key_history WHERE card_id=? AND key_version=?',
                                         (card_id, descriptor['key_version'])).fetchone()
                    if not history: fail('RECEIPT_KEY_UNKNOWN')
                    try:
                        wire.verify(bytes(history['public_key']), bytes.fromhex(receipt['signature_hex']),
                                    wire.signing_input(bytes.fromhex(receipt['descriptor_hex']), counter))
                    except (ValueError, InvalidSignature): fail('RECEIPT_SIGNATURE_INVALID')
                counter_key = str(counter).zfill(20)
                existing = db.execute('SELECT * FROM card_receipt_archive WHERE card_id=? AND sign_counter=?',
                                      (card_id, counter_key)).fetchone()
                if existing:
                    if bytes(existing['receipt']) != raw: fail('RECEIPT_COUNTER_CONFLICT', 409)
                else:
                    db.execute('INSERT INTO card_receipt_archive VALUES(?,?,?,?)',
                               (card_id, counter_key, store.seal('card_receipt_archive', 'receipt', (card_id, counter_key), raw), now()))
            digest = wire.receipt_batch_hash(raws)
            ticket = wire.archive_ticket({'card_id': card_id, 'key_version': card['key_version']},
                                         len(raws), counters[-1], digest)
            store.audit(db, user['id'], 'CARD_RECEIPTS_ARCHIVED', card_id,
                        {'count': len(raws), 'last_counter': str(counters[-1])}, request.state.correlation_id)
        # Returning an acknowledgement occurs only after the transaction commits.
        return {'archived': len(raws), 'last_counter': str(counters[-1]), **signed(ticket)}

    @app.get('/cards/{card_id}/receipt-archives')
    def archived(card_id: str, offset: int=0, limit: int=50, user=Depends(current)):
        if offset < 0 or not 1 <= limit <= 100: fail('PAGINATION_INVALID', 422)
        with store.connect() as db:
            owned(db, card_id, user)
            total = db.execute('SELECT count(*) FROM card_receipt_archive WHERE card_id=?', (card_id,)).fetchone()[0]
            rows = db.execute('SELECT * FROM card_receipt_archive WHERE card_id=? ORDER BY sign_counter LIMIT ? OFFSET ?',
                              (card_id, limit, offset)).fetchall()
        return {'total': total, 'receipts': [wire.decode_receipt(bytes(row['receipt'])) for row in rows]}

    @app.get('/me/receipt-archives')
    def all_own_archives(offset: int=0, limit: int=50, user=Depends(current)):
        if offset < 0 or not 1 <= limit <= 100: fail('PAGINATION_INVALID', 422)
        with store.connect() as db:
            total=db.execute('SELECT count(*) FROM card_receipt_archive a JOIN cards c ON c.id=a.card_id WHERE c.user_id=?',
                             (user['id'],)).fetchone()[0]
            rows=db.execute('SELECT a.* FROM card_receipt_archive a JOIN cards c ON c.id=a.card_id WHERE c.user_id=? '
                            'ORDER BY a.archived_at,a.card_id,a.sign_counter LIMIT ? OFFSET ?',
                            (user['id'],limit,offset)).fetchall()
        return {'total':total,'receipts':[wire.decode_receipt(bytes(row['receipt'])) for row in rows]}
