"""Loopback card API for the separately developed web/desktop clients."""
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import struct
import threading
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader,HTTPBearer,HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, SecretStr, field_validator
import httpx
from . import protocol as wire
from . import card_v3
from .pcsc import PCSC, CardError, checked
from .releases import Profile
from .profile_validation import profile_text

class RequestBody(BaseModel): model_config={'extra':'forbid'}
class Reader(RequestBody): reader: str = Field(min_length=1,max_length=200)
class Pin(RequestBody): pin: SecretStr = Field(min_length=6,max_length=12)
class Personalize(Pin):
    pin: SecretStr = Field(min_length=6,max_length=6)
    enrollment_id: str
    profile: Profile | None = None
    photo: 'Photo | None' = None
class PrepareEnrollment(RequestBody):
    user_id:str
    key_validity_days:int = Field(default=365,ge=1,le=365)
    pin_validity_days:int = Field(default=180,ge=1,le=365)
class ContactProfile(RequestBody):
    job_title: str|None = Field(default=None,max_length=128)
    display_name: str = Field(default='',max_length=128)
    email: str = Field(default='',max_length=128)
    department: str = Field(default='',max_length=128)

    @field_validator('*', mode='before')
    @classmethod
    def validate_profile_text(cls, value, info):
        return profile_text(info.field_name, value) if isinstance(value,str) else value
class ChangePin(RequestBody):
    old_pin: SecretStr = Field(min_length=6,max_length=12)
    new_pin: SecretStr = Field(min_length=6,max_length=6)
class Decision(Pin): challenge_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class CompleteDecision(RequestBody): receipt_index: int = Field(ge=0,le=31)
class QuotaClaim(Pin): grant_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class ProfileConsent(Pin): change_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class ExistingEnrollment(RequestBody): enrollment_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class Photo(RequestBody):
    mime_type: str = Field(pattern=r'^image/(png|jpeg)$')
    image_base64: str = Field(max_length=42668,min_length=4)
class AdminProfileRead(Pin): pass
class AdminProfileWrite(Pin):
    card_id: str
    @field_validator('card_id')
    @classmethod
    def valid_card_id(cls, value: str) -> str:
        return wire.decode_card_id(wire.card_uid(value))
    profile: Profile
    photo: Photo | None = None
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1,max_length=500)
Personalize.model_rebuild()

def create_bridge(data_dir=None,transport=None,backend_client=None):
    data_dir=Path(data_dir or os.environ.get('RELEASEPASS_DATA','data')); data_dir.mkdir(parents=True,exist_ok=True)
    pairing=data_dir/'bridge-token.txt'
    if not pairing.exists():
        try:
            with pairing.open('x') as f: f.write(secrets.token_urlsafe(32))
        except FileExistsError: pass
    secret=pairing.read_text().strip()
    client=backend_client or httpx.Client(base_url=os.environ.get('RELEASEPASS_BACKEND','http://127.0.0.1:8000'),timeout=10,trust_env=False)
    stop=threading.Event()
    def expire_idle():
        while not stop.wait(1):
            with lock:
                if state['verified_until'] and time.monotonic()>state['verified_until']: close()
                # An abandoned enrollment must not hold the card past its 5-minute backend ticket.
                elif state['enrollment'] and time.monotonic()>state['enrollment_until']: close()
    @asynccontextmanager
    async def lifespan(app):
        worker=threading.Thread(target=expire_idle,daemon=True);worker.start()
        try:yield
        finally:
            stop.set();worker.join(timeout=2)
            with lock:close(force=True)
            if backend_client is None:client.close()
    app=FastAPI(title='ReleasePass Local Card Bridge',version='0.6.0',lifespan=lifespan)
    from .maintenance import install_gate
    install_gate(app, data_dir)
    origins=os.environ.get('RELEASEPASS_ORIGINS','http://127.0.0.1:8000,http://localhost:3000,http://127.0.0.1:3000').split(',')
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST'],allow_headers=['Authorization','Content-Type','X-Bridge-Token','Idempotency-Key'])
    lock=threading.RLock(); state={'transport':transport,'login':None,'user_id':None,'verified_until':0,'card_session':None,'info':None,'enrollment':None,'enrollment_until':0,'applet_version':None}
    app.state.bridge=state

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc): return JSONResponse(status_code=422,content={'detail':{'code':'VALIDATION_ERROR','fields':[list(e['loc']) for e in exc.errors()]}})

    def reject(code,status=400): raise HTTPException(status,detail={'code':code})
    def headers(request):
        value=request.headers.get('Authorization','')
        if not value.startswith('Bearer '): reject('AUTH_REQUIRED',401)
        return {'Authorization':value}
    def remote(method,path,request,extra_headers=None,**kwargs):
        try: response=client.request(method,path,headers=headers(request)|(extra_headers or {}),**kwargs)
        except httpx.HTTPError: reject('BACKEND_UNAVAILABLE',503)
        if response.status_code>=400: raise HTTPException(response.status_code,detail=response.json().get('detail',{'code':'BACKEND_REJECTED'}))
        return response.json()
    pairing_header=APIKeyHeader(name='X-Bridge-Token',auto_error=False)
    backend_bearer=HTTPBearer(auto_error=False)
    def authorized(request: Request,pairing_token=Depends(pairing_header),credentials: HTTPAuthorizationCredentials=Depends(backend_bearer)):
        host=request.headers.get('host','').split(':')[0]
        if host not in ('127.0.0.1','localhost','testserver'): reject('HOST_FORBIDDEN',403)
        origin=request.headers.get('origin')
        if origin and origin not in origins: reject('ORIGIN_FORBIDDEN',403)
        if not hmac.compare_digest(pairing_token or '',secret): reject('BRIDGE_PAIRING_REQUIRED',401)
        return remote('GET','/me',request)
    def get_transport():
        if state['transport'] is None: state['transport']=PCSC()
        return state['transport']
    def close(force=False):
        # The native web keeps the reader for the login, but never keeps PIN
        # authorization just because a page is still open or changes routes.
        if not force and getattr(app.state,'persistent_connections',False) and state['login']:
            try:
                checked(get_transport().transmit(wire.command(0x21)))
                state['card_session']=None; state['enrollment']=None; state['verified_until']=0
                return
            except Exception:
                # A missing/broken reader cannot safely remain marked connected.
                pass
        if state['transport']: state['transport'].disconnect()
        for key in ('login','user_id','card_session','info','enrollment','applet_version'): state[key]=None
        state['verified_until']=0
    def disconnect_owned(authorization):
        # Release this login's reader even if logout just expired the backend session.
        with lock:
            if state['login'] and hmac.compare_digest(state['login'],hashlib.sha256(authorization.encode()).hexdigest()):
                close(force=True)
    app.state.disconnect_owned=disconnect_owned
    def end_card_operation(authorization):
        with lock:
            if state['login'] and hmac.compare_digest(state['login'],hashlib.sha256(authorization.encode()).hexdigest()):
                close()
    app.state.end_card_operation=end_card_operation
    # Local simulator management shares the APDU lock and clears all authentication
    # before replacing the physical card behind the PC/SC reader.
    app.state.card_lock=lock
    app.state.close_card=lambda: close(force=True)
    def held_by_other(digest,user_id=None):
        # An idle persistent hold (PIN auth already cleared by close) may be taken over by another login.
        # Checked here, not only by expire_idle: per-card pool bridges run without a lifespan.
        # A PIN card_session is only live while verified_until is; enrollment while its ticket is.
        now=time.monotonic()
        busy=state['verified_until']>now or (state['enrollment'] and state['enrollment_until']>now)
        # The holder's own new login (tab closed, new tab or console) takes its card over at once.
        if user_id and state['user_id']==user_id: return False
        return bool(busy and state['login'] and state['login']!=digest)
    app.state.held_by_other=held_by_other
    def owner(request):
        if state['login']!=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(): reject('BRIDGE_SESSION_MISMATCH',403)
        if time.monotonic()>state['verified_until'] and state['verified_until']:
            close()
            if not getattr(app.state,'persistent_connections',False): reject('CARD_SESSION_EXPIRED',401)
    def send(ins,data=b''):
        try:
            command=card_v3.command if state['applet_version']==3 else wire.command
            # Enrollment returns a public key and signed proof even for a small
            # input profile. Always include extended Le (Case 4), otherwise the
            # applet sees no response capacity and rejects with 6700.
            return checked(get_transport().transmit(command(ins,data,extended=ins in (0x30,0x40,0x42,0x51,0x52,0x53,0x60,0x61,0x64,0x70,0x71,0x72,0x74,0x79,0x7A,0x7B,0x7C,0x7D))))
        except CardError as error:
            if error.code not in ('PIN_INVALID','CARD_BLOCKED','PIN_REQUIRED','PIN_REUSED','CARD_STATE_INVALID','APDU_DATA_INVALID','APDU_LENGTH_INVALID','QUOTA_INSUFFICIENT'):
                close()
            detail={'code':error.code}
            if error.sw:
                detail['sw']=f'{error.sw:04X}'
                if error.code=='PIN_INVALID': detail['retries']=error.sw&15
            raise HTTPException(409 if error.code=='READER_BUSY' else 400,detail=detail)
    def verify_pin(value):
        pin=value.get_secret_value()
        if not pin.isascii() or not pin.isdigit(): reject('PIN_FORMAT_INVALID',422)
        state['card_session']=None; state['verified_until']=time.monotonic()+300
        send(0x20,pin.encode('ascii'))

    def operate(ins,data,request,edit_id=None):
        info=wire.decode_info(send(0x10))
        nonce=send(0x75)
        options={}
        if edit_id: options={'profile_edit_id':edit_id,'payload_hex':data.hex()}
        elif state['applet_version']==3 and ins==0x31: options={'payload_hex':data.hex()}
        permit=remote('POST',f"/cards/{info['card_id']}/operation-grants",request,
            extra_headers={'X-Card-Session':state['card_session']} if state['card_session'] else None,json={
            'nonce_hex':nonce.hex(),'operation':ins,'payload_sha256':hashlib.sha256(data).hexdigest(),
            'key_version':info['key_version'],**options})
        send(0x76,wire.envelope(bytes.fromhex(permit['ticket_hex']),bytes.fromhex(permit['signature_hex'])))
        return send(ins,data)

    @app.get('/health')
    def health(): return {'status':'ok','transport':'windows-pcsc' if transport is None else 'test-injected','deployment_enabled':False}
    @app.get('/readers')
    def readers(user=Depends(authorized)):
        with lock:
            try: return {'readers':get_transport().readers()}
            except CardError as error: reject(error.code,503)

    @app.post('/connect')
    def connect(body: Reader,request: Request,user=Depends(authorized)):
        with lock:
            digest=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(); mine=state['login']==digest
            if held_by_other(digest,user.get('id')): reject('READER_BUSY',409)
            if mine and getattr(app.state,'persistent_connections',False) and getattr(get_transport(),'reader',None)==body.reader:
                state['info']=wire.decode_info(send(0x10)); state['verified_until']=time.monotonic()+300
                return state['info']
            close(force=True)
            try:
                get_transport().connect(body.reader)
                checked(get_transport().transmit(bytes.fromhex('00A40400')+bytes([len(wire.AID)])+wire.AID))
                info=wire.decode_info(send(0x10))
            except CardError as error: close(); reject(error.code,409)
            except ValueError: close(); reject('APPLET_PROTOCOL_MISMATCH',409)
            except BaseException: close(); raise
            state['login']=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(); state['info']=info; state['user_id']=user.get('id')
            capability=send(0x15)
            state['applet_version']=capability[0] if len(capability)==1 else None
            state['verified_until']=time.monotonic()+300
            return info

    @app.post('/enrollments/prepare')
    def prepare(body: PrepareEnrollment,request: Request,user=Depends(authorized)):
        # Admin obtains the signed personalization ticket; PIN never reaches backend.
        if not user['is_admin']: reject('FORBIDDEN',403)
        with lock:
            owner(request)
            ticket=remote('POST','/cards/enrollments',request,json=body.model_dump())
            state['enrollment']=ticket; state['enrollment_until']=time.monotonic()+300
        return ticket

    @app.post('/enrollments/prepare-existing')
    def prepare_existing(body: ExistingEnrollment,request: Request,user=Depends(authorized)):
        # Backend only releases the ticket to the account that opened the enrollment.
        with lock:
            owner(request)
            ticket=remote('POST',f'/cards/enrollments/{body.enrollment_id}/prepare',request)
            state['enrollment']=ticket; state['enrollment_until']=time.monotonic()+300
            return ticket

    @app.post('/enrollments/personalize')
    def personalize(body: Personalize,request: Request,user=Depends(authorized)):
        pin=body.pin.get_secret_value()
        if not pin.isascii() or not pin.isdigit(): reject('PIN_FORMAT_INVALID',422)
        with lock:
            owner(request); ticket=state['enrollment']
            if not ticket or ticket['id']!=body.enrollment_id: reject('ENROLLMENT_MISMATCH',409)
            # A non-admin may only personalize their own card.
            if not user['is_admin'] and ticket['user_id']!=user['id']: reject('FORBIDDEN',403)
            if ticket.get('initial_pin_required'):
                pin='111111'
                body.pin=SecretStr(pin)
            if body.photo: validated_photo(body.photo)
            if state['applet_version']==3 and body.profile is not None and not ticket.get('completed'):
                remote('POST',f"/cards/enrollments/{ticket['id']}/profile",request,
                    extra_headers={'Idempotency-Key':'enroll-profile:'+ticket['id']},
                    json=body.profile.model_dump(exclude_none=True)|{'photo':body.photo.model_dump() if body.photo else None})
            packet=wire.envelope(bytes.fromhex(ticket['ticket_hex']),bytes.fromhex(ticket['signature_hex']))+bytes([len(pin)])+pin.encode('ascii')
            if body.profile is not None:
                try:
                    fields=body.profile.model_dump(exclude_none=True)
                    profile=card_v3.profile(fields) if state['applet_version']==3 else wire.encode_profile(fields)
                except ValueError: reject('PROFILE_INVALID',422)
                packet+=len(profile).to_bytes(2,'big')+profile
            info=wire.decode_info(send(0x10))
            if info['personalized']:
                if info['card_id']!=ticket['card_id']: reject('ENROLLMENT_MISMATCH',409)
                verify_pin(body.pin)
                result=send(0x12)
            else: result=send(0x70,packet)
            if len(result)<68: reject('INVALID_CARD_RESPONSE',502)
            point=result[:65]; signature=result[67:]
            if int.from_bytes(result[65:67],'big')!=len(signature): reject('INVALID_CARD_RESPONSE',502)
            capabilities=send(0x16)
            proof_body={'public_key_hex':point.hex(),'signature_hex':signature.hex(),'applet_version':state['applet_version']}
            if len(capabilities)>14 and capabilities[14]==1:
                proof_body['pin_unlock_signature_hex']=send(0x7D,bytes.fromhex(ticket['ticket_hex'])[-32:]).hex()
            card=remote('POST',f"/cards/enrollments/{ticket['id']}/complete",request,json=proof_body)
            if len(capabilities)>11 and capabilities[11]==2:
                verify_pin(body.pin)
                public=send(0x79)
                package=remote('POST',f"/cards/{card['id']}/recovery-provision",request,json={'public_proof_hex':public.hex()})
                receipt=send(0x7A,wire.envelope(bytes.fromhex(package['ticket_hex']),bytes.fromhex(package['signature_hex']))+bytes.fromhex(package['ciphertext_hex']))
                remote('POST',f"/cards/{card['id']}/recovery-provision/complete",request,json={'signature_hex':receipt.hex()})
            if body.photo and state['applet_version']==3:
                try:
                    snapshot=remote('GET',f"/cards/{card['id']}/managed-profile",request)
                    admin_profile_access(request,body.pin,profile=body.profile.model_dump(exclude_none=True),
                        photo=body.photo.model_dump(),expected_version=snapshot['profile_version'],
                        reason='Ảnh hồ sơ khi cấp thẻ mới')
                except HTTPException as error:
                    close()
                    return card|{'photo_stored':False,'card_issued':True,'photo_error':error.detail}
            close()
            return card|{'photo_stored':bool(body.photo)}

    def synchronize_pin_state(info,request):
        challenge=remote('POST',f"/cards/{info['card_id']}/pin-state-challenges",request)
        packet=wire.envelope(bytes.fromhex(challenge['ticket_hex']),bytes.fromhex(challenge['signature_hex']))
        raw=send(0x74,packet)
        if len(raw)<13 or raw[4]!=len(raw)-5:
            close(); reject('INVALID_CARD_RESPONSE',502)
        return remote('POST',f"/cards/{info['card_id']}/pin-state-challenges/{challenge['id']}/complete",request,
                      json={'generation':int.from_bytes(raw[:4],'big'),'signature_hex':raw[5:].hex()})

    def authenticate(body,request,user):
        owner(request); info=wire.decode_info(send(0x10))
        if info['user_id']!=user['id']: reject('CARD_OWNER_MISMATCH',403)
        registry=remote('GET',f"/cards/{info['card_id']}",request)
        rotated=False
        if registry.get('key_status')=='EXPIRED' or registry['key_version']!=info['key_version']:
            rotation=remote('POST',f"/cards/{info['card_id']}/key-rotations",request)
            if not rotation['rotation_required']: reject('CARD_KEY_VERSION_MISMATCH',409)
            verify_pin(body.pin)
            if info['key_version']==rotation['old_version']:
                packet=wire.envelope(bytes.fromhex(rotation['ticket_hex']),bytes.fromhex(rotation['signature_hex']))
                raw=send(0x71,packet)
            elif info['key_version']==rotation['new_version']:
                raw=send(0x72)
            else: reject('CARD_KEY_VERSION_MISMATCH',409)
            result=wire.decode_rotation_proof(raw)
            if result['ticket_hex']!=rotation['ticket_hex']: reject('ROTATION_MISMATCH',409)
            try:
                remote('POST',f"/cards/{info['card_id']}/key-rotations/{rotation['id']}/complete",request,json=result)
            except BaseException:
                close(); raise
            rotated=True
        verify_pin(body.pin)
        try:
            pin_state=synchronize_pin_state(info,request)
        except BaseException:
            close(); raise
        if pin_state['pin_change_required']:
            state['info']=wire.decode_info(send(0x10))
            return {'verified':False,'pin_verified':True,'pin_change_required':True,
                    'card_id':info['card_id'],'pin_expires_at':pin_state['pin_expires_at'],
                    'key_rotated':rotated,'key_version':state['info']['key_version']}
        challenge=remote('POST',f"/cards/{info['card_id']}/auth-challenges",request)
        verify_pin(body.pin)
        signature=send(0x23,wire.envelope(bytes.fromhex(challenge['ticket_hex']),bytes.fromhex(challenge['signature_hex'])))
        try: result=remote('POST',f"/card-auth-challenges/{challenge['id']}/complete",request,json={'signature_hex':signature.hex()})
        except BaseException: close(); raise
        state['card_session']=result['card_session_token']; state['verified_until']=time.monotonic()+300
        state['info']=wire.decode_info(send(0x10))
        return {'verified':True,'card_id':info['card_id'],'expires_at':result['expires_at'],
                'key_rotated':rotated,'key_version':state['info']['key_version'],'pin_change_required':False}

    @app.post('/verify-pin')
    def verify(body: Pin,request: Request,user=Depends(authorized)):
        with lock:
            return authenticate(body,request,user)

    @app.post('/submissions/sign')
    def sign_submission(body: Decision,request: Request,user=Depends(authorized)):
        # The backend's dedicated operation binds this PIN-gated proof to the
        # Developer's exact request, revision and login. It is not an approval.
        with lock:
            owner(request)
            info=wire.decode_info(send(0x10))
            if info['user_id']!=user['id']:reject('CARD_OWNER_MISMATCH',403)
            prepared=remote('GET',f"/submission-challenges/{body.challenge_id}",request)
            content=prepared['descriptor']
            if (prepared['card_id']!=info['card_id'] or content['requester_id']!=user['id']
                or not any(m['role']=='DEVELOPER' and m['project_id']==content['project_id'] for m in user.get('memberships',[]))):
                reject('CARD_OWNER_MISMATCH',403)
            try:
                verify_pin(body.pin)
                pin_state=synchronize_pin_state(info,request)
                if pin_state['pin_change_required']:reject('PIN_CHANGE_REQUIRED',409)
                verify_pin(body.pin)
                signature=send(0x23,wire.envelope(bytes.fromhex(prepared['ticket_hex']),bytes.fromhex(prepared['signature_hex'])))
                return {'revision':prepared['revision'],'confirmation_id':prepared['id'],'signature_hex':signature.hex()}
            finally:close()

    def protected(request,user):
        owner(request)
        info=wire.decode_info(send(0x10))
        if info['user_id']!=user['id']: reject('CARD_OWNER_MISMATCH',403)
        if not state['card_session'] or not info['verified']: reject('CARD_AUTH_REQUIRED',401)
        try:
            result=client.get(f"/cards/{info['card_id']}/access",
                headers=headers(request)|{'X-Card-Session':state['card_session']})
        except httpx.HTTPError: close(); reject('BACKEND_UNAVAILABLE',503)
        if result.status_code>=400:
            if result.json().get('detail',{}).get('code')=='CARD_REVOKED':
                try: operate(0x30,b'',request)
                except HTTPException: pass
            close(); raise HTTPException(result.status_code,detail=result.json()['detail'])
        return info

    @app.get('/storage')
    def storage(request: Request,user=Depends(authorized)):
        with lock:
            owner(request)
            raw=send(0x13)
            if len(raw)!=35: reject('INVALID_CARD_RESPONSE',502)
            return {'crypto_profile':raw[0],'kdf':'PBKDF2-HMAC-SHA256',
                'iterations':int.from_bytes(raw[1:3],'big'),'salt_hex':raw[3:19].hex(),
                'receipt_count':int.from_bytes(raw[19:21],'big'),'receipt_capacity':int.from_bytes(raw[21:23],'big'),
                'max_profile_bytes':int.from_bytes(raw[23:25],'big'),'max_receipt_bytes':int.from_bytes(raw[25:27],'big'),
                'sign_counter':str(int.from_bytes(raw[27:35],'big'))}

    @app.get('/profile')
    def read_profile(request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            return {'profile':wire.decode_profile(operate(0x30,b'',request)),'source':'card'}

    @app.post('/profile')
    def update_profile(body: ContactProfile,request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            current_profile=wire.decode_profile(operate(0x30,b'',request))
            for field in ('display_name','department','job_title'):
                submitted=body.model_dump(exclude_unset=True).get(field)
                if submitted is not None and submitted!=current_profile.get(field,''):
                    reject('ADMIN_PROFILE_REQUIRED',403)
            result=current_profile|{'email':body.email}
            try: encoded=wire.encode_profile(result)
            except ValueError: reject('PROFILE_INVALID',422)
            operate(0x31,encoded,request)
            return {'profile':wire.decode_profile(operate(0x30,b'',request)),'source':'card','synced':False}

    @app.post('/profile/sync')
    def sync_profile(request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            profile=wire.decode_profile(operate(0x30,b'',request))
            result=remote('PUT','/me/profile',request,
                extra_headers={'X-Card-Session':state['card_session']},json=profile)
            return result|{'synced':True}

    @app.post('/change-pin')
    def change_pin(body: ChangePin,request: Request,user=Depends(authorized)):
        old_pin=body.old_pin.get_secret_value(); new_pin=body.new_pin.get_secret_value()
        if not old_pin.isascii() or not old_pin.isdigit() or not new_pin.isascii() or not new_pin.isdigit():
            reject('PIN_FORMAT_INVALID',422)
        with lock:
            # Old-PIN verification remains available after PIN expiry. Only a
            # signed increment of the on-card generation can start a new cycle.
            authenticate(Pin(pin=body.old_pin),request,user)
            info=wire.decode_info(send(0x10))
            packet=bytes([len(old_pin)])+old_pin.encode('ascii')+bytes([len(new_pin)])+new_pin.encode('ascii')
            state['card_session']=None
            try:
                send(0x22,packet)
            except HTTPException as error:
                if error.detail.get('code')!='PIN_REUSED': close()
                raise
            except BaseException:
                close(); raise
            try:
                verify_pin(body.new_pin)
                synchronize_pin_state(info,request)
                remote('POST',f"/cards/{info['card_id']}/sessions/end",request)
            except HTTPException as error:
                raise HTTPException(error.status_code,detail={'code':'PIN_CHANGED_SYNC_REQUIRED',
                    'pin_changed':True,'backend_error':error.detail}) from None
            finally: close()
            return {'pin_changed':True,'reconnect_required':True}

    @app.get('/receipts')
    def receipts(request: Request,offset: int=0,limit: int=8,user=Depends(authorized)):
        if offset<0 or offset>32 or limit<1 or limit>32: reject('PAGINATION_INVALID',422)
        with lock:
            protected(request,user)
            raw=operate(0x41,offset.to_bytes(2,'big')+bytes([limit]),request)
            if len(raw)<5 or len(raw)!=5+raw[4]*2: reject('INVALID_CARD_RESPONSE',502)
            entries=[];grant_entries=[]
            for position in range(5,len(raw),2):
                index=int.from_bytes(raw[position:position+2],'big')
                parsed={'index':index,**wire.decode_receipt(operate(0x42,index.to_bytes(2,'big'),request))}
                (entries if 'descriptor' in parsed else grant_entries).append(parsed)
            return {'total':int.from_bytes(raw[:2],'big'),'offset':offset,'receipts':entries,'grant_receipts':grant_entries}

    @app.get('/receipts/{index}')
    def receipt(index: int,request: Request,user=Depends(authorized)):
        if index<0 or index>31: reject('RECEIPT_INDEX_INVALID',422)
        with lock:
            protected(request,user)
            return {'index':index,**wire.decode_receipt(operate(0x42,index.to_bytes(2,'big'),request))}

    def archive_current(request):
        info=wire.decode_info(send(0x10))
        storage=send(0x13)
        count=int.from_bytes(storage[19:21],'big')
        if not count:return {'archived':0}
        raws=[operate(0x42,index.to_bytes(2,'big'),request) for index in range(count)]
        acknowledgement=remote('POST',f"/cards/{info['card_id']}/receipt-archives",request,
                               json={'receipts_hex':[raw.hex() for raw in raws]})
        packet=wire.envelope(bytes.fromhex(acknowledgement['ticket_hex']),bytes.fromhex(acknowledgement['signature_hex']))
        operate(0x43,packet,request)
        return {'archived':acknowledgement['archived'],'counter_preserved':acknowledgement['last_counter']}

    @app.post('/receipts/archive')
    def archive_receipts(request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            return archive_current(request)

    def require_v3():
        if state['applet_version']!=3:reject('CARD_UPGRADE_REQUIRED',409)

    def require_unlimited():
        require_v3()
        raw=send(0x16)
        if len(raw)<14 or raw[13]!=1:reject('CARD_UPGRADE_REQUIRED',409)

    def reconcile_counters(request):
        require_unlimited()
        info=wire.decode_info(send(0x10))
        checkpoint=remote('GET',f"/cards/{info['card_id']}/signing-state",request)
        count=int.from_bytes(send(0x13)[19:21],'big')
        for index in range(count):
            raw=operate(0x42,index.to_bytes(2,'big'),request)
            parsed=wire.decode_receipt(raw)
            if int(parsed['sign_counter'])>int(checkpoint['sign_counter']):
                checkpoint=remote('POST',f"/cards/{info['card_id']}/decision-receipts",request,json={'receipt_hex':raw.hex()})
        actual=operate(0x50,b'',request)
        if len(actual)!=24 or int.from_bytes(actual[16:24],'big')!=int(checkpoint['sign_counter']):
            reject('CARD_STATE_INVALID',409)
        return checkpoint|{'card_id':info['card_id'],'source':'card-and-verified-counter'}

    @app.get('/capabilities')
    def capabilities(request:Request,user=Depends(authorized)):
        with lock:
            owner(request)
            if state['applet_version']!=3:return {'applet_version':state['applet_version'],'quota_supported':False,'photo_supported':False}
            raw=send(0x16)
            if len(raw) not in (11,12,13,14,15):reject('INVALID_CARD_RESPONSE',502)
            return {'applet_version':raw[0],'profile_schema':raw[1],'unlimited_signing':len(raw)>13 and raw[13]==1,'quota_supported':False,
                'photo_supported':bool(raw[3]),'photo_max_bytes':int.from_bytes(raw[4:6],'big'),
                'photo_chunk_bytes':int.from_bytes(raw[6:8],'big'),'profile_max_bytes':int.from_bytes(raw[8:10],'big'),'pin_recovery_supported':len(raw)>11 and raw[11] in (1,2),
                'owner_recovery_supported':len(raw)>11 and raw[11]==2,'pin_unlock_supported':len(raw)>14 and raw[14]==1,
                'data_key_model':('PIN_SALT_WRAPPED_RANDOM_AES' if len(raw)>12 and raw[12] in (3,4) else 'PIN_WRAPPED_RANDOM_AES' if len(raw)>12 and raw[12]==2 else 'PIN_DERIVED_AES')}

    @app.get('/signing-state')
    def signing_state(request:Request,user=Depends(authorized)):
        with lock:
            protected(request,user);return reconcile_counters(request)

    @app.post('/profile/photo')
    def write_photo(body:Photo,request:Request,user=Depends(authorized)):
        reject('ADMIN_PROFILE_REQUIRED',403)
    def validated_photo(body):
        import base64
        try:
            image=base64.b64decode(body.image_base64,validate=True)
            if not 1<=len(image)<=card_v3.PHOTO_MAX:raise ValueError()
            if body.mime_type=='image/png' and not image.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError()
            if body.mime_type=='image/jpeg' and not image.startswith(b'\xff\xd8\xff'):raise ValueError()
        except ValueError:reject('PHOTO_INVALID',422)
        return image

    def admin_profile_access(request,pin,profile=None,photo=None,expected_version=None,reason='Đọc hồ sơ trên thẻ',change_id=None):
        import base64
        wrote=False
        owner(request); require_v3()
        info=wire.decode_info(send(0x10))
        if not info['personalized']:reject('CARD_NOT_PERSONALIZED',409)
        try:
            if change_id:
                prepared=remote('POST',f'/profile-changes/{change_id}/prepare',request,
                    extra_headers={'Idempotency-Key':secrets.token_hex(16)})
                if prepared['card_id']!=info['card_id']:reject('CARD_OWNER_MISMATCH',403)
                profile=prepared['profile'];photo=prepared['photo']
            else:
                prepared=remote('POST',f"/cards/{info['card_id']}/profile-access",request,
                    extra_headers={'Idempotency-Key':secrets.token_hex(16)},json={
                        'profile':profile,'photo':photo,'expected_version':expected_version,'reason':reason})
        except BaseException:
            close();raise
        try:
            verify_pin(pin)
            signature=send(0x23,wire.envelope(bytes.fromhex(prepared['ticket_hex']),bytes.fromhex(prepared['signature_hex'])))
            approved=remote('POST',f"/profile-access/{prepared['id']}/authenticate",request,
                extra_headers={'Idempotency-Key':'profile-auth:'+prepared['id']},json={'signature_hex':signature.hex()})
            def scoped(ins,data=b''):return operate(ins,data,request,prepared['id'])
            current=wire.decode_profile(scoped(0x30))
            image_result=None
            if profile is not None:
                if profile['employee_code']!=current['employee_code']:reject('EMPLOYEE_CODE_IMMUTABLE',409)
                scoped(0x31,card_v3.profile(profile))
                wrote=True
                current=wire.decode_profile(scoped(0x30))
                if current!=profile:reject('PROFILE_READBACK_INVALID',502)
                if photo:
                    photo_body=Photo(**photo);image=validated_photo(photo_body)
                    metadata=len(image).to_bytes(2,'big')+bytes([2 if photo_body.mime_type=='image/png' else 1])+hashlib.sha256(image).digest()
                    upload=scoped(0x61,metadata)
                    for offset in range(0,len(image),1000):
                        scoped(0x62,upload+(offset//1000).to_bytes(2,'big')+image[offset:offset+1000])
                    scoped(0x63,upload)
            meta=scoped(0x60);size=int.from_bytes(meta[:2],'big')
            if size:
                raw=b''.join(scoped(0x64,i.to_bytes(2,'big')) for i in range((size+999)//1000))
                if len(raw)!=size or hashlib.sha256(raw).digest()!=meta[3:35]:reject('PHOTO_INTEGRITY_INVALID',502)
                if photo and raw!=image:reject('PHOTO_INTEGRITY_INVALID',502)
                image_result={'image_base64':base64.b64encode(raw).decode(),'mime_type':'image/png' if meta[2]==2 else 'image/jpeg'}
            # Identity proofs are single-use per successful PIN verification.
            verify_pin(pin)
            proof=send(0x23,wire.envelope(bytes.fromhex(approved['ticket_hex']),bytes.fromhex(approved['signature_hex'])))
            completed=remote('POST',f"/profile-access/{prepared['id']}/complete",request,
                extra_headers={'Idempotency-Key':'profile-done:'+prepared['id']},json={'signature_hex':proof.hex()})
            return {'profile':current,'photo':image_result,'source':'card',**completed}
        except HTTPException as error:
            if wrote:
                raise HTTPException(error.status_code,detail={'code':'PROFILE_SYNC_REQUIRED',
                    'card_may_be_updated':True}) from None
            raise
        finally:close()

    @app.post('/profile/change')
    def consent_profile(body:ProfileConsent,request:Request,user=Depends(authorized)):
        with lock:
            owner(request)
            if wire.decode_info(send(0x10))['user_id']!=user['id']:reject('CARD_OWNER_MISMATCH',403)
            return admin_profile_access(request,body.pin,change_id=body.change_id)

    @app.post('/admin/profile/read')
    def admin_read_profile(body:AdminProfileRead,request:Request,user=Depends(authorized)):
        if not user['is_admin']:reject('FORBIDDEN',403)
        with lock:return admin_profile_access(request,body.pin)

    @app.post('/admin/profile')
    def admin_write_profile(body:AdminProfileWrite,request:Request,user=Depends(authorized)):
        if not user['is_admin']:reject('FORBIDDEN',403)
        if body.photo:validated_photo(body.photo)
        with lock:
            owner(request)
            if wire.decode_info(send(0x10))['card_id']!=body.card_id:
                close();reject('CARD_OWNER_MISMATCH',409)
            return admin_profile_access(request,body.pin,profile=body.profile.model_dump(exclude_none=True),
                photo=body.photo.model_dump() if body.photo else None,expected_version=body.expected_version,reason=body.reason)

    @app.get('/profile/photo')
    def read_photo(request:Request,user=Depends(authorized)):
        import base64
        with lock:
            protected(request,user);require_v3()
            meta=operate(0x60,b'',request);size=int.from_bytes(meta[:2],'big')
            if not size:return {'has_photo':False}
            raw=b''.join(operate(0x64,index.to_bytes(2,'big'),request) for index in range((size+999)//1000))
            if len(raw)!=size or hashlib.sha256(raw).digest()!=meta[3:35]:reject('PHOTO_INTEGRITY_INVALID',502)
            return {'has_photo':True,'image_base64':base64.b64encode(raw).decode(),'mime_type':'image/png' if meta[2]==2 else 'image/jpeg',
                'sha256':meta[3:35].hex(),'photo_version':int.from_bytes(meta[35:39],'big')}

    @app.post('/control/sync')
    def sync_control(request: Request,user=Depends(authorized)):
        if not user['is_admin']: reject('FORBIDDEN',403)
        with lock:
            owner(request)
            info=wire.decode_info(send(0x10))
            registry=remote('GET',f"/cards/{info['card_id']}",request)
            if registry['status']=='ACTIVE':
                return {'status':'active','persisted_on_card':False}
            try: operate(0x30,b'',request)
            except HTTPException as error:
                if error.detail.get('code')=='CARD_REVOKED_ON_CARD':
                    return {'status':'revoked','persisted_on_card':True}
                raise
            return {'status':'active'}

    def complete_receipt(result,request):
        if 'descriptor' not in result:reject('NOT_A_DECISION_RECEIPT',422)
        challenge_id=result['descriptor']['challenge_id']
        proof={'sign_counter':result['sign_counter'],'signature_hex':result['signature_hex']}
        if result.get('receipt_hex'):proof['receipt_hex']=result['receipt_hex']
        try:
            approval=remote('POST',f'/signing-challenges/{challenge_id}/complete',request,
                extra_headers={'Idempotency-Key':request.headers.get('Idempotency-Key','decision-'+challenge_id)},
                json=proof)
        except HTTPException as error:
            raise HTTPException(error.status_code,detail={'code':'CARD_SIGNED_BACKEND_REJECTED',
                'card_signed':True,'receipt':result,'backend_error':error.detail}) from None
        return {'backend_accepted':True,'receipt':result,'approval':approval}

    @app.post('/decisions/sign')
    def sign_decision(body: Decision,request: Request,user=Depends(authorized)):
        with lock:
            owner(request)
            challenge=remote('GET',f'/signing-challenges/{body.challenge_id}',request)
            info=wire.decode_info(send(0x10))
            if challenge['card_id']!=info['card_id'] or info['user_id']!=user['id']:
                reject('CARD_OWNER_MISMATCH',403)
            require_unlimited()
            # AUTH_PROOF consumes its own permission. SIGN_DECISION has a separate
            # one-use permission granted by this same fresh PIN presentation.
            authenticate(body,request,user)
            storage=send(0x13)
            if int.from_bytes(storage[19:21],'big')>=int.from_bytes(storage[21:23],'big'):
                archive_current(request)
            if state['applet_version']==3:
                reconcile_counters(request)
                fresh=remote('POST',f'/signing-challenges/{body.challenge_id}/card-ticket',request)
                if fresh.get('receipt_hex'):
                    return complete_receipt(wire.decode_receipt(bytes.fromhex(fresh['receipt_hex'])),request)
                challenge.update(fresh)
            descriptor=bytes.fromhex(challenge['descriptor_hex'])
            packet=len(descriptor).to_bytes(2,'big')+descriptor+wire.envelope(
                bytes.fromhex(challenge['ticket_hex']),bytes.fromhex(challenge['signature_hex']))
            result=wire.decode_receipt(operate(0x40,packet,request))
            if result['descriptor_hex']!=challenge['descriptor_hex']:
                close(); reject('INVALID_CARD_RESPONSE',502)
            if state['applet_version']==3:
                remote('POST',f"/cards/{info['card_id']}/decision-receipts",request,json={'receipt_hex':result['receipt_hex']})
            return complete_receipt(result,request)

    @app.post('/decisions/complete')
    def recover_decision(body: CompleteDecision,request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            result=wire.decode_receipt(operate(0x42,body.receipt_index.to_bytes(2,'big'),request))
            return complete_receipt(result,request)

    @app.post('/deployments/{deployment_id}/run')
    def run_deployment(deployment_id: str,request: Request,user=Depends(authorized)):
        # Running Android uses the registered runner credential. The caller must
        # own the prepared job and still have Operator membership for its project.
        import uuid
        from .runner import LocalRunner
        try: deployment_id=str(uuid.UUID(deployment_id))
        except ValueError: reject('DEPLOYMENT_ID_INVALID',422)
        job=remote('GET',f'/deployments/{deployment_id}',request)
        release=remote('GET',f"/release-requests/{job['request_id']}",request)
        if job['operator_id']!=user['id'] or not any(
                membership['project_id']==release['project_id'] and membership['role']=='APPROVER'
                for membership in user['memberships']):
            reject('FORBIDDEN',403)
        configuration_path=data_dir/'runner-config.json'
        if not configuration_path.exists(): reject('LOCAL_RUNNER_NOT_CONFIGURED',503)
        import json
        configuration=json.loads(configuration_path.read_text())
        if configuration.get('id')!=job['runner_id']: reject('RUNNER_TARGET_MISMATCH',409)
        runner=LocalRunner(configuration,data_dir/'runner')
        try:
            return runner.run(deployment_id)
        except (ValueError,RuntimeError,OSError,httpx.HTTPError) as error:
            code=str(error) if isinstance(error,(ValueError,RuntimeError)) else 'RUNNER_UNAVAILABLE'
            if not code.replace('_','').isalnum(): code='RUNNER_UNAVAILABLE'
            reject(code,409)
        finally: runner.close()

    @app.get('/session')
    def session(request: Request,user=Depends(authorized)):
        with lock:
            owner(request); info=wire.decode_info(send(0x10))
            if state['card_session']:
                try: r=client.get(f"/cards/{info['card_id']}/access",headers={**headers(request),'X-Card-Session':state['card_session']})
                except httpx.HTTPError: close(); reject('BACKEND_UNAVAILABLE',503)
                if r.status_code>=400: close(); raise HTTPException(r.status_code,detail=r.json()['detail'])
            return info|{'backend_authenticated':bool(state['card_session'])}

    @app.post('/disconnect')
    def disconnect(request: Request,user=Depends(authorized)):
        with lock:
            if state['login']!=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(): reject('BRIDGE_SESSION_MISMATCH',403)
            close(force=True)
        return {'status':'disconnected'}
    return app
