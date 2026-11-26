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
from pydantic import BaseModel, Field, SecretStr
import httpx
from . import protocol as wire
from . import card_v3
from .pcsc import PCSC, CardError, checked
from .releases import Profile

class RequestBody(BaseModel): model_config={'extra':'forbid'}
class Reader(RequestBody): reader: str = Field(min_length=1,max_length=200)
class Pin(RequestBody): pin: SecretStr = Field(min_length=6,max_length=12)
class Personalize(Pin):
    enrollment_id: str
    profile: Profile | None = None
class PrepareEnrollment(RequestBody):
    user_id:str
    key_validity_days:int = Field(default=365,ge=1,le=365)
    pin_validity_days:int = Field(default=180,ge=1,le=365)
class ContactProfile(RequestBody):
    job_title: str|None = Field(default=None,max_length=128)
    display_name: str = Field(default='',max_length=128)
    email: str = Field(default='',max_length=128)
    department: str = Field(default='',max_length=128)
class ChangePin(RequestBody):
    old_pin: SecretStr = Field(min_length=6,max_length=12)
    new_pin: SecretStr = Field(min_length=6,max_length=12)
class Decision(Pin): challenge_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class CompleteDecision(RequestBody): receipt_index: int = Field(ge=0,le=31)
class QuotaClaim(Pin): grant_id: str = Field(pattern=r'^[0-9a-fA-F-]{36}$')
class Photo(RequestBody):
    mime_type: str = Field(pattern=r'^image/(png|jpeg)$')
    image_base64: str = Field(max_length=42668,min_length=4)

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
    @asynccontextmanager
    async def lifespan(app):
        worker=threading.Thread(target=expire_idle,daemon=True);worker.start()
        try:yield
        finally:
            stop.set();worker.join(timeout=2)
            with lock:close()
            if backend_client is None:client.close()
    app=FastAPI(title='ReleasePass Local Card Bridge',version='0.6.0',lifespan=lifespan)
    from .maintenance import install_gate
    install_gate(app, data_dir)
    origins=os.environ.get('RELEASEPASS_ORIGINS','http://127.0.0.1:8000,http://localhost:3000,http://127.0.0.1:3000').split(',')
    app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=['GET','POST'],allow_headers=['Authorization','Content-Type','X-Bridge-Token','Idempotency-Key'])
    lock=threading.RLock(); state={'transport':transport,'login':None,'verified_until':0,'card_session':None,'info':None,'enrollment':None,'applet_version':None}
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
    def close():
        if state['transport']: state['transport'].disconnect()
        for key in ('login','card_session','info','enrollment','applet_version'): state[key]=None
        state['verified_until']=0
    def owner(request):
        if state['login']!=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(): reject('BRIDGE_SESSION_MISMATCH',403)
        if time.monotonic()>state['verified_until'] and state['verified_until']:
            close(); reject('CARD_SESSION_EXPIRED',401)
    def send(ins,data=b''):
        try:
            command=card_v3.command if state['applet_version']==3 else wire.command
            return checked(get_transport().transmit(command(ins,data,extended=ins in (0x30,0x40,0x42,0x51,0x52,0x53,0x60,0x61,0x64,0x71,0x72,0x74))))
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

    def operate(ins,data,request):
        info=wire.decode_info(send(0x10))
        nonce=send(0x75)
        permit=remote('POST',f"/cards/{info['card_id']}/operation-grants",request,json={
            'nonce_hex':nonce.hex(),'operation':ins,'payload_sha256':hashlib.sha256(data).hexdigest(),
            'key_version':info['key_version']})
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
            if state['login'] and state['login']!=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(): reject('READER_BUSY',409)
            close()
            try:
                get_transport().connect(body.reader)
                checked(get_transport().transmit(bytes.fromhex('00A40400')+bytes([len(wire.AID)])+wire.AID))
                info=wire.decode_info(send(0x10))
            except CardError as error: close(); reject(error.code,409)
            except ValueError: close(); reject('APPLET_PROTOCOL_MISMATCH',409)
            except BaseException: close(); raise
            state['login']=hashlib.sha256(headers(request)['Authorization'].encode()).hexdigest(); state['info']=info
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
            state['enrollment']=ticket
        return ticket

    @app.post('/enrollments/personalize')
    def personalize(body: Personalize,request: Request,user=Depends(authorized)):
        if not user['is_admin']: reject('FORBIDDEN',403)
        pin=body.pin.get_secret_value()
        if not pin.isascii() or not pin.isdigit(): reject('PIN_FORMAT_INVALID',422)
        with lock:
            owner(request); ticket=state['enrollment']
            if not ticket or ticket['id']!=body.enrollment_id: reject('ENROLLMENT_MISMATCH',409)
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
            card=remote('POST',f"/cards/enrollments/{ticket['id']}/complete",request,json={'public_key_hex':point.hex(),'signature_hex':signature.hex(),'applet_version':state['applet_version']})
            close()
            return card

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
            result=current_profile|body.model_dump(exclude_none=True)
            try: encoded=wire.encode_profile(result)
            except ValueError: reject('PROFILE_INVALID',422)
            operate(0x31,encoded,request)
            return {'profile':wire.decode_profile(operate(0x30,b'',request)),'source':'card','synced':False}

    @app.post('/profile/sync')
    def sync_profile(request: Request,user=Depends(authorized)):
        with lock:
            protected(request,user)
            profile=wire.decode_profile(operate(0x30,b'',request))
            result=remote('PUT','/me/profile',request,json=profile)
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

    def reconcile_quota(request):
        require_v3()
        info=wire.decode_info(send(0x10))
        checkpoint=remote('GET',f"/cards/{info['card_id']}/quota",request)
        count=int.from_bytes(send(0x13)[19:21],'big')
        for index in range(count):
            raw=operate(0x42,index.to_bytes(2,'big'),request)
            parsed=wire.decode_receipt(raw)
            if int(parsed['sign_counter'])>int(checkpoint['sign_counter']):
                checkpoint=remote('POST',f"/cards/{info['card_id']}/quota-receipts",request,json={'receipt_hex':raw.hex()})
        actual=operate(0x50,b'',request)
        values=struct.unpack('>QQQ',actual)
        if values!=(int(checkpoint['balance']),int(checkpoint['grant_sequence']),int(checkpoint['sign_counter'])):
            reject('QUOTA_RECONCILIATION_REQUIRED',409)
        return checkpoint|{'card_id':info['card_id'],'source':'card-and-verified-ledger'}

    @app.get('/capabilities')
    def capabilities(request:Request,user=Depends(authorized)):
        with lock:
            owner(request)
            if state['applet_version']!=3:return {'applet_version':state['applet_version'],'quota_supported':False,'photo_supported':False}
            raw=send(0x16)
            if len(raw)!=11:reject('INVALID_CARD_RESPONSE',502)
            return {'applet_version':raw[0],'profile_schema':raw[1],'quota_supported':bool(raw[2]),
                'photo_supported':bool(raw[3]),'photo_max_bytes':int.from_bytes(raw[4:6],'big'),
                'photo_chunk_bytes':int.from_bytes(raw[6:8],'big'),'profile_max_bytes':int.from_bytes(raw[8:10],'big')}

    @app.get('/quota')
    def quota(request:Request,user=Depends(authorized)):
        with lock:
            protected(request,user);return reconcile_quota(request)

    @app.post('/quota/reconcile')
    def quota_reconcile(request:Request,user=Depends(authorized)):
        with lock:
            protected(request,user);return reconcile_quota(request)

    @app.post('/quota/claim')
    def quota_claim(body:QuotaClaim,request:Request,user=Depends(authorized)):
        with lock:
            authenticate(body,request,user);require_v3()
            info=state['info'];reconcile_quota(request)
            grants=remote('GET',f"/cards/{info['card_id']}/quota-grants",request)
            grant=next((g for g in grants if g['id']==body.grant_id),None)
            if not grant:reject('GRANT_NOT_FOUND',404)
            if grant['status']=='ACCEPTED':return {'backend_accepted':True,'already_accepted':True,**reconcile_quota(request)}
            storage=send(0x13)
            if int.from_bytes(storage[19:21],'big')>=32:archive_current(request)
            raw=operate(0x51,b'',request)
            balance,sequence,counter=struct.unpack('>QQQ',raw[32:])
            ticket=remote('POST',f'/quota-grants/{body.grant_id}/claim-challenges',request,json={
                'nonce_hex':raw[:32].hex(),'balance':str(balance),'grant_sequence':str(sequence),
                'sign_counter':str(counter),'key_version':info['key_version']})
            packet=wire.envelope(bytes.fromhex(ticket['ticket_hex']),bytes.fromhex(ticket['signature_hex']))
            receipt=operate(0x52,packet,request)
            parsed=wire.decode_receipt(receipt)
            try:checkpoint=remote('POST',f"/cards/{info['card_id']}/quota-receipts",request,json={'receipt_hex':receipt.hex()})
            except HTTPException as error:
                raise HTTPException(error.status_code,detail={'code':'QUOTA_RECONCILIATION_REQUIRED','card_received':True,
                    'operation_id':ticket['operation_id'],'receipt':parsed}) from None
            return {'backend_accepted':True,'receipt':parsed,**checkpoint}

    @app.post('/profile/photo')
    def write_photo(body:Photo,request:Request,user=Depends(authorized)):
        import base64
        try:
            image=base64.b64decode(body.image_base64,validate=True)
            if not 1<=len(image)<=card_v3.PHOTO_MAX:raise ValueError()
            if body.mime_type=='image/png' and not image.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError()
            if body.mime_type=='image/jpeg' and not image.startswith(b'\xff\xd8\xff'):raise ValueError()
        except ValueError:reject('PHOTO_INVALID',422)
        with lock:
            protected(request,user);require_v3()
            metadata=len(image).to_bytes(2,'big')+bytes([2 if body.mime_type=='image/png' else 1])+hashlib.sha256(image).digest()
            upload=operate(0x61,metadata,request)
            try:
                for offset in range(0,len(image),1000):
                    operate(0x62,upload+(offset//1000).to_bytes(2,'big')+image[offset:offset+1000],request)
                operate(0x63,upload,request)
            except BaseException:
                try:operate(0x65,b'',request)
                except Exception:pass
                raise
            return {'stored_on_card':True,'size_bytes':len(image),'sha256':hashlib.sha256(image).hexdigest()}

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
            # AUTH_PROOF consumes its own permission. SIGN_DECISION has a separate
            # one-use permission granted by this same fresh PIN presentation.
            authenticate(body,request,user)
            storage=send(0x13)
            if int.from_bytes(storage[19:21],'big')>=int.from_bytes(storage[21:23],'big'):
                archive_current(request)
            if state['applet_version']==3:
                reconcile_quota(request)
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
                remote('POST',f"/cards/{info['card_id']}/quota-receipts",request,json={'receipt_hex':result['receipt_hex']})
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
                membership['project_id']==release['project_id'] and membership['role']=='OPERATOR'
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
        with lock: owner(request); close()
        return {'status':'disconnected'}
    return app
