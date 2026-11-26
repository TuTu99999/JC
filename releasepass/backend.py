"""ReleasePass backend with card identity, release decisions and deployment authorization."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import uuid
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from . import protocol as wire
from .store import Store, now, password_hash, password_matches, token_digest
from .card_keys import DAY, DEFAULT_VALIDITY_DAYS, WARNING_DAYS, public_lifetime, require_usable_key, expire_due_keys
from .pin_policy import DEFAULT_PIN_DAYS, public_pin_policy, require_current_pin, expire_due_pins, install_pin_routes
from .responses import TokenResponse,UserResponse,MeResponse,ProjectResponse,CardResponse,EnrollmentResponse,ChallengeResponse,CardAuthResponse,CardAccessResponse,AuditResponse

def fail(code, status=400): raise HTTPException(status, detail={'code': code})
def uuid_string(): return str(uuid.uuid4())

class RequestBody(BaseModel):
    model_config={'extra':'forbid'}
class Login(RequestBody):
    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=256)
class NewUser(RequestBody):
    username: str = Field(pattern=r'^[A-Za-z0-9_.-]{3,80}$')
    password: SecretStr = Field(min_length=12, max_length=256)
class UserState(RequestBody): active: bool
class Project(RequestBody): name: str = Field(min_length=1,max_length=120)
class Membership(RequestBody):
    user_id: str
    role: Literal['DEVELOPER','APPROVER','OPERATOR','AUDITOR']
class Enrollment(RequestBody):
    user_id: str
    key_validity_days: int = Field(default=DEFAULT_VALIDITY_DAYS, ge=1, le=DEFAULT_VALIDITY_DAYS)
    pin_validity_days: int = Field(default=DEFAULT_PIN_DAYS, ge=1, le=365)
class Completion(RequestBody):
    applet_version: int = Field(default=2,ge=2,le=3)
    public_key_hex: str = Field(pattern=r'^04[0-9a-fA-F]{128}$')
    signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')
class Reason(RequestBody): reason: str = Field(min_length=3,max_length=500,pattern=r'\S')
class AuthProof(RequestBody): signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')

def create_app(data_dir=None):
    data_dir=Path(data_dir or os.environ.get('RELEASEPASS_DATA','data'))
    data_dir.mkdir(parents=True,exist_ok=True)
    store=Store(data_dir/'releasepass.db')
    key_path=data_dir/'backend-key.pem'
    if not key_path.exists():
        # Exclusive creation prevents concurrent initializers overwriting the trust anchor.
        key=ec.generate_private_key(ec.SECP256R1())
        try:
            with key_path.open('xb') as f:
                f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        except FileExistsError: pass
    key=serialization.load_pem_private_key(key_path.read_bytes(),password=None)
    app=FastAPI(title='ReleasePass Phase 0–6 API',version='0.6.0')
    from .maintenance import install_gate
    install_gate(app, data_dir, runner_reports=True)
    app.state.store=store; app.state.key=key
    origins=os.environ.get('RELEASEPASS_ORIGINS','http://127.0.0.1:8000,http://localhost:3000,http://127.0.0.1:3000').split(',')
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST','PUT','DELETE'],allow_headers=['Authorization','Content-Type','X-Card-Session','X-Correlation-ID','Idempotency-Key'])
    security=HTTPBearer(auto_error=False)
    dummy_password=password_hash(secrets.token_urlsafe(24))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):
        return JSONResponse(status_code=422,content={'detail':{'code':'VALIDATION_ERROR','fields':[list(e['loc']) for e in exc.errors()]}})

    @app.middleware('http')
    async def correlation(request, call_next):
        request.state.correlation_id=uuid_string()
        response=await call_next(request)
        response.headers['X-Correlation-ID']=request.state.correlation_id
        if request.url.path == '/demo' or request.url.path.startswith('/demo/'):
            response.headers['Cache-Control']='no-store'
            response.headers['Referrer-Policy']='no-referrer'
            response.headers['X-Content-Type-Options']='nosniff'
            response.headers['X-Frame-Options']='DENY'
            response.headers['Content-Security-Policy']=(
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "connect-src 'self' http://127.0.0.1:8765; "
                "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
        return response

    def current(credentials: HTTPAuthorizationCredentials=Depends(security)):
        if not credentials or credentials.scheme.lower()!='bearer': fail('AUTH_REQUIRED',401)
        digest=token_digest(credentials.credentials)
        with store.connect() as db:
            row=db.execute('SELECT u.* FROM users u JOIN login_tokens t ON t.user_id=u.id WHERE t.digest=? AND t.expires_at>? AND u.active=1',(digest,now())).fetchone()
        if not row: fail('AUTH_INVALID',401)
        expire_due_keys(store)
        expire_due_pins(store)
        user=dict(row); user.pop('password_hash'); user['login_digest']=digest
        return user
    def admin(user=Depends(current)):
        if not user['is_admin']: fail('FORBIDDEN',403)
        return user
    def approver(db, user_id):
        return db.execute("SELECT 1 FROM memberships WHERE user_id=? AND role='APPROVER'",(user_id,)).fetchone() is not None
    def signed(ticket):
        return dict(ticket_hex=ticket.hex(),signature_hex=key.sign(ticket,ec.ECDSA(hashes.SHA256())).hex())
    def public_card(row):
        d=dict(row)
        if 'public_key' in d: d['public_key_hex']=bytes(d.pop('public_key')).hex()
        return d | public_lifetime(row) | public_pin_policy(row)
    def invalidate(db, card_id):
        db.execute('DELETE FROM card_sessions WHERE card_id=?',(card_id,))
        db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'",(card_id,))
        db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'",(card_id,))
        db.execute("UPDATE approvals SET status='REVOKED' WHERE card_id=? AND status='ISSUED'",(card_id,))
        db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='CARD_REVOKED' WHERE status='PREPARED' AND approval_id IN (SELECT id FROM approvals WHERE card_id=?)",(now(),card_id))

    @app.get('/health')
    def health(): return {'status':'ok','phase':'0-6','deployment_enabled':True,
                          'database':store.dialect,'database_encryption':'AES-256-GCM' if store.cipher else 'none'}
    @app.get('/trust-anchor')
    def trust_anchor(): return {'algorithm':'ECDSA_P256_SHA256','public_key_hex':wire.public_point(key.public_key()).hex()}

    @app.post('/auth/login',response_model=TokenResponse)
    def login(body: Login, request: Request):
        with store.connect(write=True) as db:
            previous=db.execute('SELECT * FROM login_failures WHERE username=?',(body.username,)).fetchone()
            if previous and previous['failures']>=5 and previous['until_at']>now(): fail('LOGIN_RATE_LIMITED',429)
            row=db.execute('SELECT * FROM users WHERE username=?',(body.username,)).fetchone()
            valid=password_matches(body.password.get_secret_value(),row['password_hash'] if row else dummy_password)
            if not valid or not row or not row['active']:
                count=(previous['failures'] if previous and previous['until_at']>now() else 0)+1
                db.execute('INSERT INTO login_failures VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET failures=excluded.failures,until_at=excluded.until_at',(body.username,count,now()+60))
                store.audit(db,None,'LOGIN_FAILED',None,{},request.state.correlation_id)
                # Commit failure counts before returning the rejection.
                invalid=True
            else:
                invalid=False
                db.execute('DELETE FROM login_failures WHERE username=?',(body.username,))
                token=secrets.token_urlsafe(32); expiry=now()+3600
                db.execute('INSERT INTO login_tokens VALUES(?,?,?)',(token_digest(token),row['id'],expiry))
                store.audit(db,row['id'],'LOGIN',row['id'],{},request.state.correlation_id)
        if invalid: fail('LOGIN_INVALID',401)
        return {'access_token':token,'token_type':'bearer','expires_at':expiry}

    @app.get('/me',response_model=MeResponse)
    def me(user=Depends(current)):
        with store.connect() as db:
            memberships=[dict(r) for r in db.execute('SELECT project_id,role FROM memberships WHERE user_id=?',(user['id'],))]
        return {k:v for k,v in user.items() if k!='login_digest'}|{'memberships':memberships}

    @app.post('/auth/logout')
    def logout(request: Request,user=Depends(current)):
        with store.connect(write=True) as db:
            db.execute('DELETE FROM login_tokens WHERE digest=?',(user['login_digest'],))
            db.execute('DELETE FROM card_sessions WHERE login_digest=?',(user['login_digest'],))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE login_digest=? AND status='PENDING'",(user['login_digest'],))
            store.audit(db,user['id'],'LOGOUT',user['id'],{},request.state.correlation_id)
        return {'status':'logged_out'}

    @app.get('/users',response_model=list[UserResponse])
    def users(user=Depends(admin)):
        with store.connect() as db: return [dict(r) for r in db.execute('SELECT id,username,active,is_admin FROM users ORDER BY username')]

    @app.post('/users',status_code=201)
    def create_user(body: NewUser, request: Request,user=Depends(admin)):
        user_id=uuid_string()
        try:
            with store.connect(write=True) as db:
                db.execute('INSERT INTO users(id,username,password_hash) VALUES(?,?,?)',(user_id,body.username,password_hash(body.password.get_secret_value())))
                store.audit(db,user['id'],'USER_CREATED',user_id,{},request.state.correlation_id)
        except sqlite3.IntegrityError: fail('USERNAME_EXISTS',409)
        return {'id':user_id,'username':body.username}

    @app.post('/users/{user_id}/state')
    def user_state(user_id: str,body: UserState,request: Request,user=Depends(admin)):
        if user_id==user['id']: fail('CANNOT_DISABLE_SELF',409)
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM users WHERE id=?',(user_id,)).fetchone(): fail('USER_NOT_FOUND',404)
            db.execute('UPDATE users SET active=? WHERE id=?',(int(body.active),user_id))
            if not body.active:
                db.execute("UPDATE approvals SET status='REVOKED' WHERE status='ISSUED' AND card_id IN (SELECT id FROM cards WHERE user_id=?)",(user_id,))
                db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE status='PENDING' AND card_id IN (SELECT id FROM cards WHERE user_id=?)",(user_id,))
                db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='APPROVER_DISABLED' WHERE status='PREPARED' AND approval_id IN (SELECT a.id FROM approvals a JOIN cards c ON c.id=a.card_id WHERE c.user_id=?)",(now(),user_id))
            db.execute('DELETE FROM login_tokens WHERE user_id=?',(user_id,))
            db.execute('DELETE FROM card_sessions WHERE user_id=?',(user_id,))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE user_id=? AND status='PENDING'",(user_id,))
            store.audit(db,user['id'],'USER_STATE_CHANGED',user_id,{'active':body.active},request.state.correlation_id)
        return {'status':'updated'}

    @app.get('/projects',response_model=list[ProjectResponse])
    def projects(user=Depends(current)):
        with store.connect() as db:
            query='SELECT * FROM projects' if user['is_admin'] else 'SELECT DISTINCT p.* FROM projects p JOIN memberships m ON p.id=m.project_id WHERE m.user_id=?'
            return [dict(r) for r in db.execute(query,() if user['is_admin'] else (user['id'],))]

    @app.post('/projects',status_code=201,response_model=ProjectResponse)
    def create_project(body: Project,request: Request,user=Depends(admin)):
        project_id=uuid_string()
        with store.connect(write=True) as db:
            db.execute('INSERT INTO projects VALUES(?,?)',(project_id,body.name))
            store.audit(db,user['id'],'PROJECT_CREATED',project_id,{},request.state.correlation_id)
        return {'id':project_id,'name':body.name}

    @app.post('/projects/{project_id}/members')
    def member(project_id: str,body: Membership,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): fail('PROJECT_NOT_FOUND',404)
            if not db.execute('SELECT 1 FROM users WHERE id=? AND active=1',(body.user_id,)).fetchone(): fail('USER_NOT_FOUND',404)
            db.execute('INSERT OR IGNORE INTO memberships VALUES(?,?,?)',(body.user_id,project_id,body.role))
            store.audit(db,user['id'],'ROLE_GRANTED',body.user_id,{'project_id':project_id,'role':body.role},request.state.correlation_id)
        return {'status':'granted'}

    @app.delete('/projects/{project_id}/members/{user_id}/{role}')
    def remove_member(project_id: str,user_id: str,role: str,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            db.execute('DELETE FROM memberships WHERE user_id=? AND project_id=? AND role=?',(user_id,project_id,role))
            if role=='APPROVER':
                db.execute("UPDATE approvals SET status='REVOKED' WHERE status='ISSUED' AND card_id IN (SELECT id FROM cards WHERE user_id=?) AND request_id IN (SELECT id FROM release_requests WHERE project_id=?)",(user_id,project_id))
                db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE status='PENDING' AND card_id IN (SELECT id FROM cards WHERE user_id=?) AND request_id IN (SELECT id FROM release_requests WHERE project_id=?)",(user_id,project_id))
                db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='APPROVER_ROLE_REMOVED' WHERE status='PREPARED' AND approval_id IN (SELECT a.id FROM approvals a JOIN cards c ON c.id=a.card_id JOIN release_requests r ON r.id=a.request_id WHERE c.user_id=? AND r.project_id=?)",(now(),user_id,project_id))
            db.execute('DELETE FROM card_sessions WHERE user_id=?',(user_id,))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE user_id=? AND status='PENDING'",(user_id,))
            store.audit(db,user['id'],'ROLE_REMOVED',user_id,{'project_id':project_id,'role':role},request.state.correlation_id)
        return {'status':'removed'}

    @app.post('/cards/enrollments',status_code=201,response_model=EnrollmentResponse)
    def enrollment(body: Enrollment,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            owner=db.execute('SELECT * FROM users WHERE id=? AND active=1',(body.user_id,)).fetchone()
            if not owner: fail('USER_NOT_FOUND',404)
            if not approver(db,body.user_id): fail('OWNER_NOT_APPROVER',403)
            pending=db.execute("SELECT 1 FROM enrollments WHERE user_id=? AND status='PENDING' AND expires_at>?",(body.user_id,now())).fetchone()
            if pending: fail('ENROLLMENT_PENDING',409)
            maximum=db.execute('SELECT MAX(version) FROM (SELECT key_version AS version FROM enrollments WHERE user_id=? UNION ALL SELECT key_version FROM cards WHERE user_id=? UNION ALL SELECT r.new_version FROM key_rotations r JOIN cards c ON c.id=r.card_id WHERE c.user_id=?)',(body.user_id,body.user_id,body.user_id)).fetchone()[0] or 0
            if maximum>=65535: fail('KEY_VERSION_EXHAUSTED',409)
            enrollment_id=uuid_string(); card_id=uuid_string(); version=maximum+1
            ticket=wire.enroll_ticket(enrollment_id,card_id,body.user_id,version,secrets.token_bytes(32)); expiry=now()+300
            db.execute('INSERT INTO enrollments(id,card_id,user_id,key_version,ticket,expires_at,status,created_by,key_validity_days,pin_validity_days) VALUES(?,?,?,?,?,?,?,?,?,?)',(enrollment_id,card_id,body.user_id,version,ticket,expiry,'PENDING',user['id'],body.key_validity_days,body.pin_validity_days))
            store.audit(db,user['id'],'ENROLLMENT_CREATED',enrollment_id,{'card_id':card_id,'owner_id':body.user_id,'key_validity_days':body.key_validity_days,'pin_validity_days':body.pin_validity_days},request.state.correlation_id)
        return {'id':enrollment_id,'card_id':card_id,'user_id':body.user_id,'key_version':version,'expires_at':expiry,'key_validity_days':body.key_validity_days,'pin_validity_days':body.pin_validity_days,**signed(ticket)}

    @app.post('/cards/enrollments/{enrollment_id}/complete',response_model=CardResponse)
    def complete(enrollment_id: str,body: Completion,request: Request,user=Depends(admin)):
        point=bytes.fromhex(body.public_key_hex); signature=bytes.fromhex(body.signature_hex)
        with store.connect(write=True) as db:
            row=db.execute('SELECT * FROM enrollments WHERE id=?',(enrollment_id,)).fetchone()
            if not row: fail('ENROLLMENT_NOT_FOUND',404)
            if row['created_by']!=user['id']: fail('ENROLLMENT_OWNER_MISMATCH',403)
            try: wire.verify(point,signature,wire.PROOF_DOMAIN+bytes(row['ticket']))
            except (ValueError,InvalidSignature): fail('SIGNATURE_INVALID')
            if row['status']=='COMPLETED':
                card=db.execute('SELECT * FROM cards WHERE id=?',(row['card_id'],)).fetchone()
                if bytes(card['public_key'])!=point: fail('IDEMPOTENCY_CONFLICT',409)
                return public_card(card)
            if row['status']!='PENDING' or row['expires_at']<=now(): fail('ENROLLMENT_EXPIRED',409)
            if not db.execute('SELECT 1 FROM users WHERE id=? AND active=1',(row['user_id'],)).fetchone() or not approver(db,row['user_id']): fail('OWNER_NOT_APPROVER',403)
            existing=db.execute("SELECT id FROM cards WHERE user_id=? AND status='ACTIVE'",(row['user_id'],)).fetchall()
            if db.execute('SELECT 1 FROM cards WHERE public_key=?',(point,)).fetchone(): fail('KEY_ALREADY_REGISTERED',409)
            for old in existing:
                db.execute("UPDATE cards SET status='REVOKED',revoked_at=?,reason='REPLACED' WHERE id=?",(now(),old['id']))
                db.execute('UPDATE card_key_history SET retired_at=COALESCE(retired_at,?) WHERE card_id=? AND key_version=(SELECT key_version FROM cards WHERE id=?)',(now(),old['id'],old['id']))
                invalidate(db,old['id'])
                store.audit(db,user['id'],'CARD_REPLACED',old['id'],{'replacement_id':row['card_id']},request.state.correlation_id)
            fingerprint=hashlib.sha256(point).hexdigest()
            issued = now()
            db.execute('INSERT INTO cards(id,user_id,key_version,public_key,fingerprint,status,issued_at,revoked_at,reason,key_expires_at) VALUES(?,?,?,?,?,?,?,?,?,?)',(row['card_id'],row['user_id'],row['key_version'],point,fingerprint,'ACTIVE',issued,None,None,issued+row['key_validity_days']*DAY))
            db.execute('UPDATE cards SET key_activated_at=?,key_validity_days=? WHERE id=?', (issued,row['key_validity_days'],row['card_id']))
            db.execute('UPDATE cards SET pin_changed_at=?,pin_validity_days=?,pin_expires_at=? WHERE id=?',
                       (issued,row['pin_validity_days'],issued+row['pin_validity_days']*DAY,row['card_id']))
            db.execute('INSERT INTO card_key_history VALUES(?,?,?,?,?,?,NULL)', (row['card_id'],row['key_version'],point,fingerprint,issued,issued+row['key_validity_days']*DAY))
            db.execute("UPDATE enrollments SET status='COMPLETED' WHERE id=?",(enrollment_id,))
            if body.applet_version==3:
                from .quota import initialize
                initialize(db,store,row['card_id'])
            store.audit(db,user['id'],'CARD_ACTIVATED',row['card_id'],{'fingerprint':fingerprint},request.state.correlation_id)
            return public_card(db.execute('SELECT * FROM cards WHERE id=?',(row['card_id'],)).fetchone())

    @app.get('/cards',response_model=list[CardResponse])
    def cards(user=Depends(current)):
        with store.connect() as db:
            return [public_card(r) for r in db.execute('SELECT * FROM cards'+('' if user['is_admin'] else ' WHERE user_id=?'),() if user['is_admin'] else (user['id'],))]

    @app.get('/cards/key-notices',response_model=list[CardResponse])
    def key_notices(user=Depends(current)):
        with store.connect() as db:
            rows = db.execute("SELECT * FROM cards WHERE status='ACTIVE' AND (key_expires_at<=? OR key_expired_at IS NOT NULL)" +
                              ('' if user['is_admin'] else ' AND user_id=?') + ' ORDER BY key_expires_at',
                              (now()+WARNING_DAYS*DAY,) + (() if user['is_admin'] else (user['id'],)))
            return [public_card(row) for row in rows]

    install_pin_routes(app,store,key,current,admin,public_card,approver)

    @app.get('/cards/{card_id}',response_model=CardResponse)
    def card(card_id: str,user=Depends(current)):
        with store.connect() as db: row=db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
        if not row: fail('CARD_NOT_FOUND',404)
        if not user['is_admin'] and row['user_id']!=user['id']: fail('FORBIDDEN',403)
        return public_card(row)

    @app.post('/cards/{card_id}/revoke')
    def revoke(card_id: str,body: Reason,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            row=db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
            if not row: fail('CARD_NOT_FOUND',404)
            if row['status']=='ACTIVE':
                db.execute("UPDATE cards SET status='REVOKED',revoked_at=?,reason=? WHERE id=?",(now(),store.seal('cards','reason',(card_id,),body.reason),card_id))
                db.execute('UPDATE card_key_history SET retired_at=COALESCE(retired_at,?) WHERE card_id=? AND key_version=?',(now(),card_id,row['key_version']))
                invalidate(db,card_id)
                store.audit(db,user['id'],'CARD_REVOKED',card_id,{'reason':body.reason},request.state.correlation_id)
        return {'id':card_id,'status':'REVOKED'}

    @app.post('/cards/{card_id}/auth-challenges',response_model=ChallengeResponse)
    def challenge(card_id: str,user=Depends(current)):
        with store.connect(write=True) as db:
            row=db.execute('SELECT * FROM cards WHERE id=?',(card_id,)).fetchone()
            if not row: fail('CARD_NOT_FOUND',404)
            if row['user_id']!=user['id']: fail('CARD_OWNER_MISMATCH',403)
            require_usable_key(row)
            require_current_pin(row)
            if not approver(db,user['id']): fail('FORBIDDEN',403)
            challenge_id=uuid_string(); expiry=min(now()+60,row['key_expires_at'],row['pin_expires_at'])
            ticket=wire.auth_ticket(challenge_id,card_id,user['id'],expiry,secrets.token_bytes(32),bytes.fromhex(user['login_digest']))
            db.execute('INSERT INTO auth_challenges VALUES(?,?,?,?,?,?,?)',(challenge_id,card_id,user['id'],user['login_digest'],ticket,expiry,'PENDING'))
        return {'id':challenge_id,'expires_at':expiry,**signed(ticket)}

    @app.post('/card-auth-challenges/{challenge_id}/complete',response_model=CardAuthResponse)
    def auth_complete(challenge_id: str,body: AuthProof,request: Request,user=Depends(current)):
        with store.connect(write=True) as db:
            row=db.execute('SELECT a.*,c.public_key,c.status AS card_status,c.key_expires_at,c.key_expired_at,c.pin_expires_at,c.pin_expired_at FROM auth_challenges a JOIN cards c ON c.id=a.card_id WHERE a.id=?',(challenge_id,)).fetchone()
            if not row: fail('CHALLENGE_NOT_FOUND',404)
            if row['user_id']!=user['id'] or row['login_digest']!=user['login_digest']: fail('CHALLENGE_OWNER_MISMATCH',403)
            require_usable_key(dict(row) | {'status':row['card_status']})
            require_current_pin(row)
            if not approver(db,user['id']): fail('FORBIDDEN',403)
            if row['status']!='PENDING' or row['expires_at']<=now(): fail('CHALLENGE_UNAVAILABLE',409)
            try: wire.verify(bytes(row['public_key']),bytes.fromhex(body.signature_hex),wire.AUTH_PROOF_DOMAIN+bytes(row['ticket']))
            except (ValueError,InvalidSignature): fail('SIGNATURE_INVALID')
            db.execute("UPDATE auth_challenges SET status='USED' WHERE id=?",(challenge_id,))
            token=secrets.token_urlsafe(32); expiry=min(now()+300,row['key_expires_at'],row['pin_expires_at'])
            db.execute('INSERT INTO card_sessions VALUES(?,?,?,?,?)',(token_digest(token),row['card_id'],user['id'],user['login_digest'],expiry))
            store.audit(db,user['id'],'CARD_AUTHENTICATED',row['card_id'],{},request.state.correlation_id)
        return {'card_session_token':token,'card_id':row['card_id'],'expires_at':expiry}

    @app.get('/cards/{card_id}/access',response_model=CardAccessResponse)
    def access(card_id: str,request: Request,user=Depends(current)):
        token=request.headers.get('X-Card-Session','')
        with store.connect() as db:
            row=db.execute('SELECT s.*,c.status AS card_status,c.key_expires_at,c.key_expired_at,c.pin_expires_at,c.pin_expired_at FROM card_sessions s JOIN cards c ON c.id=s.card_id WHERE s.digest=?',(token_digest(token),)).fetchone()
            if not row or row['expires_at']<=now(): fail('CARD_AUTH_REQUIRED',401)
            if row['card_id']!=card_id or row['user_id']!=user['id'] or row['login_digest']!=user['login_digest']: fail('CARD_SESSION_MISMATCH',403)
            require_usable_key(dict(row) | {'status':row['card_status']})
            require_current_pin(row)
            if not approver(db,user['id']): fail('FORBIDDEN',403)
        return {'allowed':True,'card_id':card_id,'expires_at':row['expires_at']}

    @app.get('/audit-events',response_model=list[AuditResponse])
    def audit(request: Request,user=Depends(current),limit: int=100):
        if not user['is_admin']: fail('FORBIDDEN',403)  # Global audit is admin-only; project audit added with project entities.
        with store.connect() as db: return [dict(r) for r in db.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ?',(min(max(limit,1),500),))]

    from .releases import install_routes
    from .rotations import install_rotation_routes
    install_rotation_routes(app,store,key,current,admin,public_card,invalidate,approver)
    from .card_controls import install_card_controls
    install_card_controls(app,store,key,current,approver)
    from .quota import install as install_quota
    install_quota(app,store,key,current,admin,approver)
    install_routes(app,store,key,current,admin,data_dir)
    app.mount('/demo', StaticFiles(directory=Path(__file__).with_name('demo'), html=True), name='demo')
    return app
