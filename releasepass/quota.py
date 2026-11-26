"""V3 encrypted quota ledger. Card receipts record facts; they do not issue approvals."""
import hashlib
import json
import struct
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from . import protocol as wire, card_v3 as v3
from .store import now


def fail(code,status=409): raise HTTPException(status,detail={'code':code})

def state(db,card_id):
    row=db.execute('SELECT * FROM card_quota_states WHERE card_id=?',(card_id,)).fetchone()
    return json.loads(bytes(row['state'])) if row else None

def save_state(db,store,card_id,value):
    encoded=store.seal('card_quota_states','state',(card_id,),json.dumps(value).encode())
    db.execute('INSERT INTO card_quota_states VALUES(?,?) ON CONFLICT(card_id) DO UPDATE SET state=excluded.state',(card_id,encoded))

def initialize(db,store,card_id):
    if state(db,card_id) is None:save_state(db,store,card_id,{'balance':'0','sequence':'0','counter':'0'})

def grant_details(row):return json.loads(bytes(row['details']))

def save_grant(db,store,row,value,status):
    db.execute('UPDATE card_quota_grants SET details=?,status=? WHERE id=?',
               (store.seal('card_quota_grants','details',(row['id'],),json.dumps(value).encode()),status,row['id']))

def public_state(value):
    return {'balance':value['balance'],'grant_sequence':value['sequence'],'sign_counter':value['counter'],'applet_version':3}

def receipt_value(raw):
    try:return v3.receipt(raw)
    except (ValueError,KeyError,TypeError,OverflowError):fail('QUOTA_RECEIPT_INVALID',400)

def record(db,store,card,raw):
    value=receipt_value(raw);d=value['details'];card_id=card['id']
    owner=d['owner_id'] if value['kind']=='GRANT_RECEIVED' else d['approver_id']
    if d['card_id']!=card_id or owner!=card['user_id']:fail('RECEIPT_OWNER_MISMATCH',400)
    history=db.execute('SELECT public_key FROM card_key_history WHERE card_id=? AND key_version=?',(card_id,d['key_version'])).fetchone()
    if not history:fail('RECEIPT_KEY_UNKNOWN',400)
    try:wire.verify(bytes(history['public_key']),value['signature'],value['signing_input'])
    except (ValueError,InvalidSignature):fail('RECEIPT_SIGNATURE_INVALID',400)
    checkpoint=state(db,card_id)
    if checkpoint is None:fail('CARD_NOT_V3')
    counter=str(value['counter']).zfill(20)
    old=db.execute('SELECT * FROM card_quota_transactions WHERE card_id=? AND sign_counter=?',(card_id,counter)).fetchone()
    if old:
        if bytes(old['receipt'])!=raw:fail('RECEIPT_COUNTER_CONFLICT')
        return value
    if value['counter']!=int(checkpoint['counter'])+1 or value['before']!=int(checkpoint['balance']):
        fail('QUOTA_RECONCILIATION_REQUIRED')
    if value['kind']=='GRANT_RECEIVED':
        grant=db.execute('SELECT * FROM card_quota_grants WHERE id=?',(d['grant_id'],)).fetchone()
        if not grant or grant['card_id']!=card_id or grant['status'] not in ('CLAIMING','ACCEPTED'):fail('GRANT_UNAVAILABLE')
        g=grant_details(grant)
        if (d['admin_id']!=grant['admin_id'] or d['operation_id']!=g.get('operation_id')
            or d['amount']!=int(g['amount']) or d['grant_sequence']!=int(checkpoint['sequence'])+1
            or d['grant_sequence']!=g.get('sequence') or value['before']!=g.get('expected_balance')
            or value['after']!=value['before']+d['amount']):fail('GRANT_RECEIPT_MISMATCH',400)
        checkpoint['sequence']=str(d['grant_sequence']);operation=d['operation_id']
        g['accepted_at']=now();save_grant(db,store,grant,g,'ACCEPTED')
    else:
        cost=0 if d['action']==3 else 1
        if value['before']<cost or value['after']!=value['before']-cost:fail('QUOTA_TRANSITION_INVALID',400)
        challenge=db.execute('SELECT * FROM decision_challenges WHERE id=?',(d['challenge_id'],)).fetchone()
        if not challenge or bytes(challenge['descriptor'])!=value['body'] or challenge['card_id']!=card_id:fail('RECEIPT_CHALLENGE_MISMATCH',400)
        operation=d['challenge_id']
    if db.execute('SELECT 1 FROM card_quota_transactions WHERE card_id=? AND operation_id=?',(card_id,operation)).fetchone():fail('QUOTA_OPERATION_CONFLICT')
    checkpoint.update(balance=str(value['after']),counter=str(value['counter']))
    save_state(db,store,card_id,checkpoint)
    db.execute('INSERT INTO card_quota_transactions VALUES(?,?,?,?,?,?)',
        (card_id,counter,operation,value['kind'],store.seal('card_quota_transactions','receipt',(card_id,counter),raw),now()))
    db.execute('INSERT INTO card_signing_counters VALUES(?,?) ON CONFLICT(card_id) DO UPDATE SET last_counter=excluded.last_counter WHERE card_signing_counters.last_counter<excluded.last_counter',
               (card_id,value['counter'].to_bytes(8,'big')))
    return value


class Grant(BaseModel):
    model_config={'extra':'forbid'}
    amount:str=Field(pattern=r'^[1-9][0-9]{0,19}$')
    reason:str=Field(min_length=3,max_length=500)
    claim_expires_at:int|None=None

class Claim(BaseModel):
    model_config={'extra':'forbid'}
    nonce_hex:str=Field(pattern=r'^[0-9a-fA-F]{64}$')
    balance:str=Field(pattern=r'^(0|[1-9][0-9]{0,19})$')
    grant_sequence:str=Field(pattern=r'^(0|[1-9][0-9]{0,19})$')
    sign_counter:str=Field(pattern=r'^(0|[1-9][0-9]{0,19})$')
    key_version:int=Field(ge=1,le=65535)

class Proof(BaseModel):
    model_config={'extra':'forbid'}
    receipt_hex:str=Field(pattern=r'^(?:[0-9a-fA-F]{2}){1,1024}$')


def install(app,store,key,current,admin,approver):
    def owned(db,card_id,user):
        card=db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
        if not card:fail('CARD_NOT_FOUND',404)
        if card['user_id']!=user['id'] and not user['is_admin']:fail('FORBIDDEN',403)
        if state(db,card_id) is None:fail('CARD_NOT_V3')
        return card
    def summary(row):return {'id':row['id'],'card_id':row['card_id'],'admin_id':row['admin_id'],'status':row['status'],**grant_details(row)}

    @app.get('/cards/{card_id}/quota')
    def quota(card_id:str,user=Depends(current)):
        with store.connect() as db:
            owned(db,card_id,user);return public_state(state(db,card_id))|{'card_id':card_id,'source':'verified-ledger'}

    @app.post('/cards/{card_id}/quota-grants')
    def create_grant(card_id:str,body:Grant,request:Request,idempotency_key:str=Header(min_length=8,max_length=128),user=Depends(admin)):
        if int(body.amount)>0xffffffffffffffff:fail('QUOTA_AMOUNT_INVALID',422)
        fingerprint=hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        grant_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'ReleasePass/quota/'+user['id']+'/'+card_id+'/'+idempotency_key))
        with store.connect(write=True) as db:
            card=owned(db,card_id,user)
            if card['status']!='ACTIVE':fail('CARD_REVOKED',403)
            existing=db.execute('SELECT * FROM card_quota_grants WHERE id=?',(grant_id,)).fetchone()
            if existing:
                if grant_details(existing)['fingerprint']!=fingerprint:fail('IDEMPOTENCY_CONFLICT')
                return summary(existing)
            expiry=body.claim_expires_at or now()+86400
            if expiry<=now() or expiry>now()+86400*30:fail('GRANT_EXPIRY_INVALID',422)
            value={'amount':body.amount,'reason':body.reason,'claim_expires_at':expiry,'created_at':now(),'fingerprint':fingerprint}
            db.execute('INSERT INTO card_quota_grants VALUES(?,?,?,?,?)',(grant_id,card_id,user['id'],'PENDING_ACCEPTANCE',store.seal('card_quota_grants','details',(grant_id,),json.dumps(value).encode())))
            store.audit(db,user['id'],'QUOTA_GRANTED',grant_id,{'card_id':card_id,'amount':body.amount,'reason':body.reason},request.state.correlation_id)
            return summary(db.execute('SELECT * FROM card_quota_grants WHERE id=?',(grant_id,)).fetchone())

    @app.get('/cards/{card_id}/quota-grants')
    def grants(card_id:str,user=Depends(current)):
        with store.connect() as db:
            owned(db,card_id,user)
            return [summary(r) for r in db.execute('SELECT * FROM card_quota_grants WHERE card_id=?',(card_id,))]

    @app.post('/quota-grants/{grant_id}/claim-challenges')
    def claim(grant_id:str,body:Claim,request:Request,user=Depends(current)):
        from .card_keys import require_usable_key
        from .pin_policy import require_current_pin
        with store.connect(write=True) as db:
            grant=db.execute('SELECT * FROM card_quota_grants WHERE id=?',(grant_id,)).fetchone()
            if not grant:fail('GRANT_NOT_FOUND',404)
            card=owned(db,grant['card_id'],user)
            if card['user_id']!=user['id'] or not approver(db,user['id']):fail('FORBIDDEN',403)
            require_usable_key(card);require_current_pin(card)
            if body.key_version!=card['key_version']:fail('CARD_KEY_VERSION_MISMATCH')
            if grant['status'] not in ('PENDING_ACCEPTANCE','CLAIMING'):fail('GRANT_UNAVAILABLE')
            g=grant_details(grant)
            if g['claim_expires_at']<=now():fail('GRANT_EXPIRED')
            checkpoint=state(db,card['id'])
            if (body.balance,body.grant_sequence,body.sign_counter)!=(checkpoint['balance'],checkpoint['sequence'],checkpoint['counter']):fail('QUOTA_RECONCILIATION_REQUIRED')
            other=db.execute("SELECT id FROM card_quota_grants WHERE card_id=? AND status='CLAIMING' AND id<>?",(card['id'],grant_id)).fetchone()
            if other:fail('QUOTA_CLAIM_PENDING')
            g.setdefault('operation_id',str(uuid.uuid4()));g.setdefault('sequence',int(checkpoint['sequence'])+1);g.setdefault('expected_balance',int(checkpoint['balance']))
            if g['sequence']!=int(checkpoint['sequence'])+1 or g['expected_balance']!=int(checkpoint['balance']):fail('QUOTA_RECONCILIATION_REQUIRED')
            issued=now();expires=min(issued+300,g['claim_expires_at'],card['key_expires_at'],card['pin_expires_at'])
            ticket=v3.quota_ticket({'card_id':card['id'],'user_id':card['user_id'],'key_version':card['key_version']},grant_id,g['sequence'],int(g['amount']),int(checkpoint['balance']),bytes.fromhex(body.nonce_hex),issued,expires,admin_id=grant['admin_id'],operation_id=g['operation_id'])
            save_grant(db,store,grant,g,'CLAIMING')
            return {'operation_id':g['operation_id'],'ticket_hex':ticket.hex(),'signature_hex':key.sign(ticket,ec.ECDSA(hashes.SHA256())).hex()}

    @app.post('/cards/{card_id}/quota-receipts')
    def evidence(card_id:str,body:Proof,request:Request,user=Depends(current)):
        with store.connect(write=True) as db:
            card=owned(db,card_id,user)
            if card['user_id']!=user['id']:fail('FORBIDDEN',403)
            raw=bytes.fromhex(body.receipt_hex);value=record(db,store,card,raw)
            store.audit(db,user['id'],'QUOTA_RECEIPT_RECORDED',card_id,{'counter':str(value['counter']),'kind':value['kind']},request.state.correlation_id)
            return {'recorded':True,**public_state(state(db,card_id))}

    @app.get('/cards/{card_id}/quota-transactions')
    def transactions(card_id:str,offset:int=0,limit:int=50,user=Depends(current)):
        if offset<0 or not 1<=limit<=100:fail('PAGINATION_INVALID',422)
        with store.connect() as db:
            owned(db,card_id,user)
            rows=db.execute('SELECT * FROM card_quota_transactions WHERE card_id=? ORDER BY sign_counter LIMIT ? OFFSET ?',(card_id,limit,offset)).fetchall()
            return {'transactions':[wire.decode_receipt(bytes(row['receipt'])) for row in rows]}
