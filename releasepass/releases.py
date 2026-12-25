"""Phase 3 profile sync and phase 4 immutable artifacts, requests and signed approvals."""
import hashlib
import json
import os
import secrets
from pathlib import Path
import sqlite3
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, ValidationInfo, field_validator
from starlette.concurrency import run_in_threadpool

from . import protocol as wire
from .apk import MAX_APK_SIZE, PACKAGE_PATTERN, file_digest, inspect_apk
from .store import now
from .card_keys import require_usable_key
from .pin_policy import require_current_pin
from .responses import ArtifactResponse, ReleaseRequestResponse, SigningChallengeResponse, ApprovalResponse, RevocationResponse
from .profile_validation import profile_text


class Body(BaseModel):
    model_config = {'extra': 'forbid'}


class Profile(Body):
    job_title: str|None = Field(default=None,max_length=128)
    display_name: str = Field(default='', max_length=128)
    employee_code: str = Field(default='', max_length=64)
    email: str = Field(default='', max_length=128)
    department: str = Field(default='', max_length=128)

    @field_validator('*', mode='before')
    @classmethod
    def validate_profile_text(cls, value, info: ValidationInfo):
        if isinstance(value, str):
            return profile_text(info.field_name, value)
        return value


class ApkPolicy(Body):
    package_name: str = Field(pattern='^' + PACKAGE_PATTERN + '$', max_length=255)
    certificate_sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class Environment(Body):
    name: str = Field(min_length=1, max_length=120)


class Device(Environment):
    serial: str = Field(pattern=r'^emulator-[0-9]{1,8}$')


class Draft(Body):
    project_id: uuid.UUID
    artifact_id: uuid.UUID
    environment_id: uuid.UUID
    device_id: uuid.UUID
    approver_id: uuid.UUID
    reason: str = Field(min_length=3, max_length=500)


class EditDraft(Draft):
    revision: int = Field(ge=1, le=0xffffffff)


class Revision(Body):
    revision: int = Field(ge=1, le=0xffffffff)


class Reject(Revision):
    reason: str = Field(min_length=3, max_length=500)


class SignChallenge(Revision):
    card_id: uuid.UUID


class DecisionProof(Body):
    receipt_hex: str|None = Field(default=None,pattern=r'^(?:[0-9a-fA-F]{2}){1,1024}$')
    sign_counter: str = Field(pattern=r'^[1-9][0-9]{0,19}$')
    signature_hex: str = Field(pattern=r'^(?:[0-9a-fA-F]{2}){8,80}$')


class Rollback(Body):
    target_deployment_id: uuid.UUID
    approver_id: uuid.UUID
    reason: str = Field(min_length=3,max_length=500)


class RevokeChallenge(Body):
    card_id: uuid.UUID
    reason: str = Field(min_length=3,max_length=500)


def install_routes(app, store, signing_key, current, admin, data_dir):
    storage = Path(data_dir) / 'artifacts'
    blobs = storage / 'blobs'
    staging = storage / 'staging'
    blobs.mkdir(parents=True, exist_ok=True)
    staging.mkdir(parents=True, exist_ok=True)

    def fail(code, status=400):
        raise HTTPException(status, detail={'code': code})

    def audit(db, user, action, entity, request, details=None):
        store.audit(db, user['id'], action, entity, details or {}, request.state.correlation_id)

    def membership(db, user, project_id, role=None):
        if role is None and user['is_admin']:
            return
        query = 'SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.user_id=? AND m.project_id=? AND u.active=1'
        parameters = (user['id'], project_id)
        if role:
            query += ' AND m.role=?'
            parameters += (role,)
        if not db.execute(query, parameters).fetchone():
            fail('FORBIDDEN', 403)

    def idempotency(db, user, operation, key, body, result=None):
        fingerprint = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        row = db.execute('SELECT * FROM api_idempotency WHERE user_id=? AND operation=? AND key=?',
                         (user['id'], operation, key)).fetchone()
        if row:
            if row['fingerprint'] != fingerprint:
                fail('IDEMPOTENCY_CONFLICT', 409)
            return json.loads(row['response'])
        if result is not None:
            db.execute('INSERT INTO api_idempotency VALUES(?,?,?,?,?)',
                       (user['id'], operation, key, fingerprint,
                        store.seal('api_idempotency', 'response', (user['id'], operation, key), json.dumps(result))))
        return None

    def artifact(db, artifact_id):
        row = db.execute('SELECT * FROM artifacts WHERE id=?', (artifact_id,)).fetchone()
        if not row:
            fail('ARTIFACT_NOT_FOUND', 404)
        return dict(row)

    def public_artifact(row):
        return dict(row) | {'version_code': str(row['version_code'])}

    def checked_artifact(row):
        path = blobs / (row['sha256'] + '.apk')
        try:
            if path.stat().st_size != row['size'] or file_digest(path) != row['sha256']:
                fail('ARTIFACT_HASH_MISMATCH', 409)
        except OSError:
            fail('ARTIFACT_UNAVAILABLE', 409)
        return path

    def release(db, request_id):
        row = db.execute('SELECT * FROM release_requests WHERE id=?', (request_id,)).fetchone()
        if not row:
            fail('REQUEST_NOT_FOUND', 404)
        return dict(row)

    def check_draft(db, user, body):
        project = body['project_id']
        membership(db, user, project, 'DEVELOPER')
        apk = artifact(db, body['artifact_id'])
        device = db.execute('SELECT d.*,e.project_id FROM devices d JOIN environments e ON e.id=d.environment_id WHERE d.id=?',
                            (body['device_id'],)).fetchone()
        if (apk['project_id'] != project or not device or device['project_id'] != project
                or device['environment_id'] != body['environment_id']):
            fail('TARGET_MISMATCH', 409)
        approver = db.execute("SELECT 1 FROM users u JOIN memberships m ON u.id=m.user_id WHERE u.id=? AND u.active=1 AND m.project_id=? AND m.role='APPROVER'",
                              (body['approver_id'], project)).fetchone()
        if not approver:
            fail('ASSIGNED_USER_NOT_APPROVER', 403)
        if body['approver_id'] == user['id']:
            fail('SELF_APPROVAL_FORBIDDEN', 403)
        checked_artifact(apk)

    def check_revision(row, expected):
        if row['revision'] != expected:
            fail('VERSION_CONFLICT', 409)

    def check_approver(db, user, row):
        membership(db, user, row['project_id'], 'APPROVER')
        if row['approver_id'] != user['id'] or row['requester_id'] == user['id']:
            fail('APPROVER_MISMATCH', 403)
        requester = db.execute("SELECT 1 FROM users u JOIN memberships m ON m.user_id=u.id WHERE u.id=? AND u.active=1 AND m.project_id=? AND m.role='DEVELOPER'",
                               (row['requester_id'], row['project_id'])).fetchone()
        if not requester:
            fail('REQUESTER_INACTIVE', 403)

    def check_card(db, user, card_id):
        row = db.execute('SELECT * FROM cards WHERE id=?', (card_id,)).fetchone()
        if not row:
            fail('CARD_NOT_FOUND', 404)
        if row['user_id'] != user['id']:
            fail('CARD_OWNER_MISMATCH', 403)
        require_usable_key(row)
        require_current_pin(row)
        return row

    def challenge_result(row):
        return {'id': row['id'], 'approval_id': row['approval_id'], 'request_id': row['request_id'],
                'revision': row['revision'], 'card_id': row['card_id'], 'status': row['status'],
                'expires_at': row['expires_at'], 'descriptor_hex': bytes(row['descriptor']).hex(),
                'descriptor_hash': row['descriptor_hash'], 'descriptor': json_descriptor(row['descriptor']),
                'ticket_hex': bytes(row['ticket']).hex(), 'signature_hex': bytes(row['backend_signature']).hex()}

    def json_descriptor(raw):
        result = wire.decode_descriptor(bytes(raw))
        result['domain'] = result['domain'].decode('ascii')
        result['version_code'] = str(result['version_code'])
        return result

    def approval_result(db, row):
        result = dict(row)
        counter = int.from_bytes(result.pop('sign_counter'), 'big')
        result['sign_counter'] = str(counter)
        for name in ('descriptor', 'signing_input', 'signature'):
            result[name + '_hex'] = bytes(result.pop(name)).hex()
        result['descriptor'] = json_descriptor(bytes.fromhex(result['descriptor_hex']))
        if result['status'] == 'ISSUED':
            if result['expires_at'] <= now():
                result['status'] = 'EXPIRED'
            else:
                valid = db.execute("SELECT 1 FROM cards c JOIN users u ON u.id=c.user_id JOIN memberships m ON m.user_id=u.id JOIN release_requests r ON r.id=? WHERE c.id=? AND c.status='ACTIVE' AND c.key_expires_at>? AND c.key_expired_at IS NULL AND c.key_version=? AND c.pin_expires_at>? AND c.pin_expired_at IS NULL AND u.active=1 AND m.project_id=r.project_id AND m.role='APPROVER' AND r.status='APPROVED' AND r.revision=?",
                                   (result['request_id'], result['card_id'],now(),result['key_version'],now(),result['revision'])).fetchone()
                if not valid:
                    result['status'] = 'INVALIDATED'
        result['effective'] = result['status'] == 'ISSUED'
        return result

    def revocation_result(row):
        result=dict(row)
        for name in ('descriptor','signing_input','signature'):
            result[name+'_hex']=bytes(result.pop(name)).hex()
        result['sign_counter']=str(int.from_bytes(result['sign_counter'],'big'))
        result['kind']='REVOCATION'
        return result

    def check_rollback_base(db,row):
        if row['action']!=2:
            return
        current_state=db.execute('SELECT deployment_id FROM device_state WHERE device_id=?',(row['device_id'],)).fetchone()
        if not current_state or current_state[0]!=row['from_deployment_id']:
            fail('VERSION_CONFLICT',409)

    @app.get('/me/profile')
    def read_synced_profile(user=Depends(current)):
        with store.connect() as db:
            row = db.execute('SELECT * FROM user_profiles WHERE user_id=?', (user['id'],)).fetchone()
        if not row:
            return {'profile': None, 'updated_at': None}
        return {'profile': wire.decode_profile(bytes(row['profile'])), 'updated_at': row['updated_at']}

    @app.put('/me/profile')
    def sync_profile(body: Profile, request: Request, user=Depends(current)):
        try:
            profile = wire.encode_profile(body.model_dump(exclude_none=True))
        except ValueError:
            fail('PROFILE_INVALID', 422)
        timestamp = now()
        with store.connect(write=True) as db:
            db.execute('INSERT INTO user_profiles VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET profile=excluded.profile,updated_at=excluded.updated_at',
                       (user['id'], store.seal('user_profiles', 'profile', (user['id'],), profile), timestamp))
            audit(db, user, 'PROFILE_SYNCED', user['id'], request)
        return {'profile': body.model_dump(), 'updated_at': timestamp, 'source': 'user-supplied-contact-data'}

    @app.post('/cards/{card_id}/sessions/end')
    def end_card_sessions(card_id: str, request: Request, user=Depends(current)):
        with store.connect(write=True) as db:
            check_card(db, user, card_id)
            db.execute('DELETE FROM card_sessions WHERE card_id=?', (card_id,))
            db.execute("UPDATE auth_challenges SET status='INVALIDATED' WHERE card_id=? AND status='PENDING'", (card_id,))
            audit(db, user, 'CARD_SESSIONS_ENDED', card_id, request)
        return {'status': 'ended'}

    @app.put('/projects/{project_id}/apk-policy')
    def set_policy(project_id: str, body: ApkPolicy, request: Request, user=Depends(admin)):
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone():
                fail('PROJECT_NOT_FOUND', 404)
            db.execute('INSERT INTO apk_policies VALUES(?,?,?) ON CONFLICT(project_id) DO UPDATE SET package_name=excluded.package_name,certificate_sha256=excluded.certificate_sha256',
                       (project_id, body.package_name, body.certificate_sha256))
            audit(db, user, 'APK_POLICY_UPDATED', project_id, request, body.model_dump())
        return body.model_dump()

    @app.get('/projects/{project_id}/apk-policy')
    def get_policy(project_id: str, user=Depends(current)):
        with store.connect() as db:
            membership(db, user, project_id)
            row = db.execute('SELECT * FROM apk_policies WHERE project_id=?', (project_id,)).fetchone()
            if not row:
                fail('PROJECT_POLICY_REQUIRED', 409)
            return dict(row)

    @app.post('/projects/{project_id}/environments')
    def create_environment(project_id: str, body: Environment, request: Request,
                           idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(admin)):
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone():
                fail('PROJECT_NOT_FOUND', 404)
            operation = 'environment:' + project_id
            existing = idempotency(db, user, operation, idempotency_key, body.model_dump())
            if existing:
                return existing
            result = {'id': str(uuid.uuid4()), 'project_id': project_id, 'name': body.name}
            db.execute('INSERT INTO environments VALUES(?,?,?)', tuple(result.values()))
            idempotency(db, user, operation, idempotency_key, body.model_dump(), result)
            audit(db, user, 'ENVIRONMENT_CREATED', result['id'], request)
        return result

    @app.get('/projects/{project_id}/environments')
    def environments(project_id: str, user=Depends(current)):
        with store.connect() as db:
            membership(db, user, project_id)
            return [dict(row) for row in db.execute('SELECT * FROM environments WHERE project_id=?', (project_id,))]

    @app.post('/environments/{environment_id}/devices')
    def create_device(environment_id: str, body: Device, request: Request,
                      idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(admin)):
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM environments WHERE id=?', (environment_id,)).fetchone():
                fail('ENVIRONMENT_NOT_FOUND', 404)
            operation = 'device:' + environment_id
            existing = idempotency(db, user, operation, idempotency_key, body.model_dump())
            if existing:
                return existing
            result = {'id': str(uuid.uuid4()), 'environment_id': environment_id, 'serial': body.serial, 'name': body.name}
            try:
                db.execute('INSERT INTO devices(id,environment_id,serial,name) VALUES(?,?,?,?)', tuple(result.values()))
            except sqlite3.IntegrityError:
                fail('DEVICE_EXISTS', 409)
            idempotency(db, user, operation, idempotency_key, body.model_dump(), result)
            audit(db, user, 'DEVICE_CREATED', result['id'], request)
        return result

    @app.get('/environments/{environment_id}/devices')
    def devices(environment_id: str, user=Depends(current)):
        with store.connect() as db:
            environment = db.execute('SELECT * FROM environments WHERE id=?', (environment_id,)).fetchone()
            if not environment:
                fail('ENVIRONMENT_NOT_FOUND', 404)
            membership(db, user, environment['project_id'])
            return [dict(row) for row in db.execute('SELECT * FROM devices WHERE environment_id=?', (environment_id,))]

    @app.post('/artifacts', status_code=201, response_model=ArtifactResponse)
    async def upload_artifact(project_id: uuid.UUID, request: Request,
                              idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        project_id = str(project_id)
        with store.connect() as db:
            membership(db, user, project_id, 'DEVELOPER')
            if not db.execute('SELECT 1 FROM apk_policies WHERE project_id=?', (project_id,)).fetchone():
                fail('PROJECT_POLICY_REQUIRED', 409)
        if request.headers.get('content-type', '').split(';')[0] not in ('application/octet-stream', 'application/vnd.android.package-archive'):
            fail('APK_CONTENT_TYPE_REQUIRED', 415)
        temporary = staging / str(uuid.uuid4())
        digest = hashlib.sha256()
        size = 0
        try:
            with temporary.open('xb') as output:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_APK_SIZE:
                        fail('APK_TOO_LARGE', 413)
                    output.write(chunk)
                    digest.update(chunk)
            if not size:
                fail('APK_EMPTY', 422)
            try:
                metadata = await run_in_threadpool(inspect_apk, temporary)
            except ValueError as error:
                fail(str(error), 422)
            except RuntimeError as error:
                fail(str(error), 503)
            sha256 = digest.hexdigest()
            operation = 'artifact:' + project_id
            fingerprint = {'sha256': sha256, 'size': size}
            with store.connect(write=True) as db:
                membership(db, user, project_id, 'DEVELOPER')
                policy = db.execute('SELECT * FROM apk_policies WHERE project_id=?', (project_id,)).fetchone()
                if not policy or any(policy[field] != metadata[field] for field in ('package_name', 'certificate_sha256')):
                    fail('APK_POLICY_MISMATCH', 409)
                existing = idempotency(db, user, operation, idempotency_key, fingerprint)
                if existing:
                    checked_artifact(existing)
                    return existing
                row = db.execute('SELECT * FROM artifacts WHERE project_id=? AND sha256=?', (project_id, sha256)).fetchone()
                if row:
                    result = dict(row)
                    checked_artifact(result)
                else:
                    blob = blobs / (sha256 + '.apk')
                    try:
                        os.link(temporary, blob)
                    except FileExistsError:
                        if blob.stat().st_size != size or file_digest(blob) != sha256:
                            fail('ARTIFACT_STORAGE_CORRUPT', 409)
                    result = {'id': str(uuid.uuid4()), 'project_id': project_id, 'sha256': sha256,
                              'storage_key': sha256 + '.apk', 'size': size, **metadata,
                              'created_by': user['id'], 'created_at': now()}
                    db.execute('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?,?)', tuple(result.values()))
                    audit(db, user, 'ARTIFACT_UPLOADED', result['id'], request, fingerprint)
                result = public_artifact(result)
                idempotency(db, user, operation, idempotency_key, fingerprint, result)
            return result
        finally:
            temporary.unlink(missing_ok=True)

    @app.get('/artifacts', response_model=list[ArtifactResponse])
    def artifacts(project_id: uuid.UUID, user=Depends(current)):
        with store.connect() as db:
            membership(db, user, str(project_id))
            return [public_artifact(row) for row in db.execute('SELECT * FROM artifacts WHERE project_id=? ORDER BY created_at DESC', (str(project_id),))]

    @app.get('/artifacts/{artifact_id}', response_model=ArtifactResponse)
    def get_artifact(artifact_id: str, user=Depends(current)):
        with store.connect() as db:
            row = artifact(db, artifact_id)
            membership(db, user, row['project_id'])
            return public_artifact(row)

    @app.get('/artifacts/{artifact_id}/download')
    def download_artifact(artifact_id: str, user=Depends(current)):
        with store.connect() as db:
            row = artifact(db, artifact_id)
            membership(db, user, row['project_id'])
            path = checked_artifact(row)
        return FileResponse(path, media_type='application/vnd.android.package-archive', filename=row['sha256'] + '.apk')

    @app.post('/release-requests', status_code=201, response_model=ReleaseRequestResponse)
    def create_release(body: Draft, request: Request,
                       idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        data = body.model_dump(mode='json')
        with store.connect(write=True) as db:
            check_draft(db, user, data)
            existing = idempotency(db, user, 'release', idempotency_key, data)
            if existing:
                return existing
            request_id = str(uuid.uuid4())
            db.execute('INSERT INTO release_requests(id,release_id,project_id,revision,artifact_id,environment_id,device_id,requester_id,approver_id,reason,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (request_id, str(uuid.uuid4()), data['project_id'], 1, data['artifact_id'],
                        data['environment_id'], data['device_id'], user['id'], data['approver_id'],
                        store.seal('release_requests', 'reason', (request_id,), data['reason']),
                        'DRAFT', now(), now()))
            result = release(db, request_id)
            idempotency(db, user, 'release', idempotency_key, data, result)
            audit(db, user, 'RELEASE_CREATED', request_id, request)
        return result

    @app.post('/rollback-requests',status_code=201,response_model=ReleaseRequestResponse)
    def create_rollback(body: Rollback,request: Request,
                        idempotency_key: str=Header(min_length=8,max_length=128),user=Depends(current)):
        data=body.model_dump(mode='json')
        with store.connect(write=True) as db:
            target=db.execute("SELECT d.*,r.project_id,r.artifact_id,r.environment_id FROM deployments d JOIN release_requests r ON r.id=d.request_id WHERE d.id=? AND d.status='SUCCEEDED'",(str(body.target_deployment_id),)).fetchone()
            if not target:
                fail('ROLLBACK_TARGET_NOT_FOUND',404)
            membership(db,user,target['project_id'],'DEVELOPER')
            existing=idempotency(db,user,'rollback',idempotency_key,data)
            if existing:
                return existing
            current_state=db.execute('SELECT deployment_id FROM device_state WHERE device_id=?',(target['device_id'],)).fetchone()
            if not current_state or current_state[0]==target['id']:
                fail('ROLLBACK_BASE_INVALID',409)
            base=db.execute("SELECT d.*,r.artifact_id FROM deployments d JOIN release_requests r ON r.id=d.request_id WHERE d.id=? AND d.status='SUCCEEDED'",(current_state[0],)).fetchone()
            if not base:
                fail('ROLLBACK_BASE_INVALID',409)
            target_apk=artifact(db,target['artifact_id'])
            base_apk=artifact(db,base['artifact_id'])
            if target_apk['package_name']!=base_apk['package_name'] or target_apk['version_code']>=base_apk['version_code']:
                fail('ROLLBACK_VERSION_INVALID',409)
            draft={'project_id':target['project_id'],'artifact_id':target['artifact_id'],'environment_id':target['environment_id'],
                   'device_id':target['device_id'],'approver_id':str(body.approver_id),'reason':body.reason}
            check_draft(db,user,draft)
            request_id=str(uuid.uuid4())
            db.execute('INSERT INTO release_requests(id,release_id,project_id,revision,artifact_id,environment_id,device_id,requester_id,approver_id,reason,status,created_at,updated_at,action,from_deployment_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (request_id,str(uuid.uuid4()),draft['project_id'],1,draft['artifact_id'],draft['environment_id'],draft['device_id'],user['id'],draft['approver_id'],store.seal('release_requests','reason',(request_id,),draft['reason']),'DRAFT',now(),now(),2,current_state[0]))
            result=release(db,request_id)
            idempotency(db,user,'rollback',idempotency_key,data,result)
            audit(db,user,'ROLLBACK_REQUEST_CREATED',request_id,request,{'target_deployment_id':target['id'],'from_deployment_id':current_state[0]})
        return result

    @app.put('/release-requests/{request_id}', response_model=ReleaseRequestResponse)
    def edit_release(request_id: str, body: EditDraft, request: Request,
                     idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        data = body.model_dump(mode='json')
        with store.connect(write=True) as db:
            row = release(db, request_id)
            check_draft(db, user, data)
            if row['requester_id'] != user['id'] or row['project_id'] != data['project_id']:
                fail('FORBIDDEN', 403)
            operation = 'edit:' + request_id
            existing = idempotency(db, user, operation, idempotency_key, data)
            if existing:
                return existing
            check_revision(row, body.revision)
            if row['status'] != 'DRAFT' or row['revision'] == 0xffffffff:
                fail('REQUEST_STATE_INVALID', 409)
            if row['action']==2 and any(data[name]!=row[name] for name in ('artifact_id','environment_id','device_id')):
                fail('ROLLBACK_TARGET_IMMUTABLE',409)
            db.execute('UPDATE release_requests SET artifact_id=?,environment_id=?,device_id=?,approver_id=?,reason=?,revision=revision+1,updated_at=? WHERE id=?',
                       (data['artifact_id'], data['environment_id'], data['device_id'], data['approver_id'],
                        store.seal('release_requests', 'reason', (request_id,), data['reason']), now(), request_id))
            result = release(db, request_id)
            idempotency(db, user, operation, idempotency_key, data, result)
            audit(db, user, 'RELEASE_EDITED', request_id, request, {'revision': result['revision']})
        return result

    @app.get('/release-requests', response_model=list[ReleaseRequestResponse])
    def releases(project_id: uuid.UUID, user=Depends(current)):
        with store.connect() as db:
            membership(db, user, str(project_id))
            return [dict(row) for row in db.execute('SELECT * FROM release_requests WHERE project_id=? ORDER BY created_at DESC', (str(project_id),))]

    @app.get('/release-requests/{request_id}', response_model=ReleaseRequestResponse)
    def get_release(request_id: str, user=Depends(current)):
        with store.connect() as db:
            row = release(db, request_id)
            membership(db, user, row['project_id'])
            return row

    def transition(db, request_id, body, request, user, key, action, target):
        row = release(db, request_id)
        membership(db, user, row['project_id'])
        if action == 'reject':
            check_approver(db, user, row)
        elif row['requester_id'] != user['id']:
            fail('FORBIDDEN', 403)
        operation = action + ':' + request_id
        data = body.model_dump()
        existing = idempotency(db, user, operation, key, data)
        if existing:
            return existing
        check_revision(row, body.revision)
        allowed = {'submit': ('DRAFT',), 'withdraw': ('DRAFT', 'PENDING_APPROVAL'),
                   'reject': ('PENDING_APPROVAL',), 'resubmit': ('APPROVED',)}[action]
        if row['status'] not in allowed:
            fail('REQUEST_STATE_INVALID', 409)
        if action in ('submit', 'resubmit'):
            check_draft(db, user, row)
            check_rollback_base(db,row)
        if action == 'resubmit':
            approvals = db.execute('SELECT * FROM approvals WHERE request_id=?', (request_id,)).fetchall()
            if any(approval_result(db, approval)['effective'] for approval in approvals):
                fail('APPROVAL_STILL_VALID', 409)
            if row['revision'] == 0xffffffff:
                fail('REVISION_EXHAUSTED', 409)
            db.execute('UPDATE release_requests SET revision=revision+1 WHERE id=?', (request_id,))
        db.execute('UPDATE release_requests SET status=?,updated_at=? WHERE id=?', (target, now(), request_id))
        db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE request_id=? AND status='PENDING'", (request_id,))
        result = release(db, request_id)
        idempotency(db, user, operation, key, data, result)
        audit(db, user, 'RELEASE_' + target, request_id, request, data)
        return result

    @app.post('/release-requests/{request_id}/submit', response_model=ReleaseRequestResponse)
    def submit(request_id: str, body: Revision, request: Request,
               idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        with store.connect(write=True) as db:
            return transition(db, request_id, body, request, user, idempotency_key, 'submit', 'PENDING_APPROVAL')

    @app.post('/release-requests/{request_id}/withdraw', response_model=ReleaseRequestResponse)
    def withdraw(request_id: str, body: Revision, request: Request,
                 idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        with store.connect(write=True) as db:
            return transition(db, request_id, body, request, user, idempotency_key, 'withdraw', 'WITHDRAWN')

    @app.post('/release-requests/{request_id}/resubmit', response_model=ReleaseRequestResponse)
    def resubmit(request_id: str, body: Revision, request: Request,
                 idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        with store.connect(write=True) as db:
            return transition(db, request_id, body, request, user, idempotency_key, 'resubmit', 'PENDING_APPROVAL')

    @app.post('/release-requests/{request_id}/reject', response_model=ReleaseRequestResponse)
    def reject(request_id: str, body: Reject, request: Request,
               idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        with store.connect(write=True) as db:
            return transition(db, request_id, body, request, user, idempotency_key, 'reject', 'REJECTED')

    @app.post('/release-requests/{request_id}/signing-challenges', status_code=201, response_model=SigningChallengeResponse)
    def create_challenge(request_id: str, body: SignChallenge, request: Request,
                         idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        with store.connect(write=True) as db:
            row = release(db, request_id)
            check_approver(db, user, row)
            card = check_card(db, user, str(body.card_id))
            operation = 'challenge:' + request_id
            data = body.model_dump(mode='json') | {'login_digest': user['login_digest']}
            existing = idempotency(db, user, operation, idempotency_key, data)
            if existing:
                return existing
            check_revision(row, body.revision)
            if row['status'] != 'PENDING_APPROVAL':
                fail('REQUEST_STATE_INVALID', 409)
            check_rollback_base(db,row)
            apk = artifact(db, row['artifact_id'])
            checked_artifact(apk)
            policy = db.execute('SELECT * FROM apk_policies WHERE project_id=?', (row['project_id'],)).fetchone()
            if not policy or any(policy[name] != apk[name] for name in ('package_name', 'certificate_sha256')):
                fail('APK_POLICY_MISMATCH', 409)
            challenge_id = str(uuid.uuid4())
            approval_id = str(uuid.uuid4())
            issued = now()
            fields = {
                'challenge_id': challenge_id, 'approval_id': approval_id, 'nonce': os.urandom(32).hex(),
                'request_id': request_id, 'release_id': row['release_id'], 'revision': row['revision'],
                'project_id': row['project_id'], 'artifact_id': apk['id'], 'package_name': apk['package_name'],
                'version_name': apk['version_name'], 'version_code': apk['version_code'],
                'apk_sha256': apk['sha256'], 'apk_size': apk['size'], 'apk_certificate_sha256': apk['certificate_sha256'],
                'environment_id': row['environment_id'], 'target_device_id': row['device_id'],
                'requester_id': row['requester_id'], 'approver_id': user['id'], 'card_id': card['id'],
                'key_version': card['key_version'], 'issued_at': issued, 'expires_at': min(issued + 1800, card['key_expires_at'], card['pin_expires_at']),
            }
            if row['action']==2:
                fields.update(action=2,from_deployment_id=row['from_deployment_id'],reason_hash=hashlib.sha256(row['reason'].encode()).hexdigest())
            descriptor = wire.encode_descriptor(fields)
            deadline = min(issued + 300, card['key_expires_at'], card['pin_expires_at'])
            from .quota import state as quota_state
            checkpoint=quota_state(db,card['id'])
            if checkpoint is not None:
                from . import card_v3
                context=json.dumps({'request':request_id,'revision':row['revision'],'artifact':apk['sha256'],
                    'device':row['device_id'],'environment':row['environment_id']},sort_keys=True).encode()
                policy_hash=hashlib.sha256(json.dumps(dict(policy),sort_keys=True).encode()).digest()
                descriptor=card_v3.descriptor(descriptor,approval_id,policy_hash,hashlib.sha256(context).digest(),1)
                ticket=card_v3.decision_ticket(descriptor,int(checkpoint['counter']),issued,deadline)
            else: ticket = wire.decision_ticket(descriptor, deadline)
            signature = signing_key.sign(ticket, ec.ECDSA(hashes.SHA256()))
            db.execute('INSERT INTO decision_challenges VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (challenge_id, approval_id, request_id, row['revision'], card['id'], user['login_digest'],
                        descriptor, hashlib.sha256(descriptor).hexdigest(), ticket, signature, deadline, 'PENDING'))
            result = challenge_result(db.execute('SELECT * FROM decision_challenges WHERE id=?', (challenge_id,)).fetchone())
            idempotency(db, user, operation, idempotency_key, data, result)
            audit(db, user, 'SIGNING_CHALLENGE_CREATED', challenge_id, request, {'descriptor_hash': result['descriptor_hash']})
        return result

    @app.post('/approvals/{approval_id}/revocation-challenges',status_code=201,response_model=SigningChallengeResponse)
    def revocation_challenge(approval_id: str,body: RevokeChallenge,request: Request,
                             idempotency_key: str=Header(min_length=8,max_length=128),user=Depends(current)):
        with store.connect(write=True) as db:
            original=db.execute('SELECT * FROM approvals WHERE id=?',(approval_id,)).fetchone()
            if not original:
                fail('APPROVAL_NOT_FOUND',404)
            row=release(db,original['request_id'])
            check_approver(db,user,row)
            card=check_card(db,user,str(body.card_id))
            data=body.model_dump(mode='json')|{'login_digest':user['login_digest']}
            existing=idempotency(db,user,'revocation:'+approval_id,idempotency_key,data)
            if existing:
                return existing
            if original['status']=='CONSUMED':
                fail('DEPLOYMENT_ALREADY_STARTED',409)
            if not approval_result(db,original)['effective']:
                fail('APPROVAL_UNAVAILABLE',409)
            fields=wire.decode_descriptor(bytes(original['descriptor']))
            fields.pop('domain')
            fields.pop('schema_version')
            for extra in ('approval_group_id','policy_hash','comparison_hash','required_approvals'):
                fields.pop(extra,None)
            for name in ('from_deployment_id','reason_hash'):
                fields.pop(name,None)
            challenge_id=str(uuid.uuid4())
            event_id=str(uuid.uuid4())
            issued=now()
            fields.update(action=3,challenge_id=challenge_id,approval_id=event_id,nonce=secrets.token_hex(32),
                          card_id=card['id'],key_version=card['key_version'],issued_at=issued,expires_at=min(issued+300,card['key_expires_at'],card['pin_expires_at']),
                          approval_to_revoke_id=approval_id,original_descriptor_hash=hashlib.sha256(original['descriptor']).hexdigest(),
                          reason_hash=hashlib.sha256(body.reason.encode()).hexdigest())
            descriptor=wire.encode_descriptor(fields)
            deadline=min(issued+300,card['key_expires_at'],card['pin_expires_at'])
            from .quota import state as quota_state
            checkpoint=quota_state(db,card['id'])
            if checkpoint is not None:
                from . import card_v3
                descriptor=card_v3.descriptor(descriptor,event_id,hashlib.sha256(b'ReleasePass/revoke').digest(),hashlib.sha256(bytes(original['descriptor'])).digest(),1)
                ticket=card_v3.decision_ticket(descriptor,int(checkpoint['counter']),issued,deadline)
            else: ticket=wire.decision_ticket(descriptor,deadline)
            signature=signing_key.sign(ticket,ec.ECDSA(hashes.SHA256()))
            db.execute('INSERT INTO decision_challenges VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (challenge_id,event_id,row['id'],row['revision'],card['id'],user['login_digest'],descriptor,
                        hashlib.sha256(descriptor).hexdigest(),ticket,signature,deadline,'PENDING'))
            result=challenge_result(db.execute('SELECT * FROM decision_challenges WHERE id=?',(challenge_id,)).fetchone())
            idempotency(db,user,'revocation:'+approval_id,idempotency_key,data,result)
            audit(db,user,'APPROVAL_REVOCATION_REQUESTED',approval_id,request,{'reason':body.reason,'reason_hash':fields['reason_hash']})
        return result

    @app.get('/signing-challenges/{challenge_id}', response_model=SigningChallengeResponse)
    def get_challenge(challenge_id: str, user=Depends(current)):
        with store.connect() as db:
            row = db.execute('SELECT * FROM decision_challenges WHERE id=?', (challenge_id,)).fetchone()
            if not row:
                fail('CHALLENGE_NOT_FOUND', 404)
            check_approver(db, user, release(db, row['request_id']))
            check_card(db, user, row['card_id'])
            if row['login_digest'] != user['login_digest']:
                fail('CHALLENGE_OWNER_MISMATCH', 403)
            if row['status'] == 'INVALIDATED':
                fail('CHALLENGE_UNAVAILABLE', 409)
            if row['status'] == 'PENDING' and row['expires_at'] <= now():
                fail('CHALLENGE_EXPIRED', 409)
            return challenge_result(row)

    @app.post('/signing-challenges/{challenge_id}/card-ticket')
    def refresh_card_ticket(challenge_id:str,request:Request,user=Depends(current)):
        from .quota import state as quota_state
        from . import card_v3
        with store.connect(write=True) as db:
            row=db.execute('SELECT * FROM decision_challenges WHERE id=?',(challenge_id,)).fetchone()
            if not row:fail('CHALLENGE_NOT_FOUND',404)
            check_approver(db,user,release(db,row['request_id']))
            card=check_card(db,user,row['card_id'])
            if row['login_digest']!=user['login_digest']:fail('CHALLENGE_OWNER_MISMATCH',403)
            checkpoint=quota_state(db,card['id'])
            if checkpoint is None:fail('CARD_NOT_V3')
            saved=db.execute('SELECT * FROM card_quota_transactions WHERE card_id=? AND operation_id=?',(card['id'],challenge_id)).fetchone()
            if saved:return {'receipt_hex':bytes(saved['receipt']).hex()}
            if row['status']!='PENDING' or row['expires_at']<=now():fail('CHALLENGE_UNAVAILABLE')
            ticket=card_v3.decision_ticket(bytes(row['descriptor']),int(checkpoint['counter']),now(),row['expires_at'])
            signature=signing_key.sign(ticket,ec.ECDSA(hashes.SHA256()))
            db.execute('UPDATE decision_challenges SET ticket=?,backend_signature=? WHERE id=?',(ticket,signature,challenge_id))
            return {'ticket_hex':ticket.hex(),'signature_hex':signature.hex()}

    @app.post('/signing-challenges/{challenge_id}/complete', response_model=ApprovalResponse|RevocationResponse)
    def complete_challenge(challenge_id: str, body: DecisionProof, request: Request,
                           idempotency_key: str = Header(min_length=8, max_length=128), user=Depends(current)):
        counter_value = int(body.sign_counter)
        if counter_value > 0xffffffffffffffff:
            fail('SIGN_COUNTER_INVALID', 422)
        counter = counter_value.to_bytes(8, 'big')
        signature = bytes.fromhex(body.signature_hex)
        with store.connect(write=True) as db:
            row = db.execute('SELECT * FROM decision_challenges WHERE id=?', (challenge_id,)).fetchone()
            if not row:
                fail('CHALLENGE_NOT_FOUND', 404)
            release_row = release(db, row['request_id'])
            check_approver(db, user, release_row)
            card = check_card(db, user, row['card_id'])
            if row['login_digest'] != user['login_digest']:
                fail('CHALLENGE_OWNER_MISMATCH', 403)
            from .quota import state as quota_state, record as record_quota
            is_v3=quota_state(db,card['id']) is not None
            proof_input=None
            if is_v3:
                if not body.receipt_hex: fail('V3_RECEIPT_REQUIRED',422)
                raw_receipt=bytes.fromhex(body.receipt_hex)
                value=record_quota(db,store,card,raw_receipt)
                if (value['kind']!='DECISION' or value['body']!=bytes(row['descriptor'])
                    or value['counter']!=counter_value or value['signature']!=signature):
                    fail('RECEIPT_CHALLENGE_MISMATCH',400)
                proof_input=value['signing_input']
            if row['status'] == 'COMPLETED':
                approval = db.execute('SELECT * FROM approvals WHERE challenge_id=?', (challenge_id,)).fetchone()
                if not approval:
                    revocation=db.execute('SELECT * FROM revocations WHERE challenge_id=?',(challenge_id,)).fetchone()
                    if not revocation or bytes(revocation['sign_counter'])!=counter or bytes(revocation['signature'])!=signature:
                        fail('IDEMPOTENCY_CONFLICT',409)
                    return revocation_result(revocation)
                if bytes(approval['sign_counter']) != counter or bytes(approval['signature']) != signature:
                    fail('IDEMPOTENCY_CONFLICT', 409)
                return approval_result(db, approval)
            if row['status']=='PENDING' and row['expires_at']<=now():
                expired_input=proof_input if is_v3 else wire.signing_input(bytes(row['descriptor']),counter_value)
                try:
                    wire.verify(bytes(card['public_key']),signature,expired_input)
                except (ValueError,InvalidSignature):
                    fail('SIGNATURE_INVALID',400)
                db.execute('INSERT OR IGNORE INTO rejected_signatures VALUES(?,?,?,?,?,?)',
                           (challenge_id,counter,expired_input,signature,now(),'CHALLENGE_EXPIRED'))
                audit(db,user,'SIGNATURE_RECEIVED_AFTER_EXPIRY',challenge_id,request,{'sign_counter':body.sign_counter})
                return JSONResponse(status_code=409,content={'detail':{'code':'CHALLENGE_UNAVAILABLE','evidence_recorded':True}})
            if row['status'] != 'PENDING':
                fail('CHALLENGE_UNAVAILABLE', 409)
            fields = wire.decode_descriptor(bytes(row['descriptor']))
            if fields['expires_at'] <= now():
                fail('APPROVAL_EXPIRED', 409)
            check_revision(release_row, row['revision'])
            if fields['action']==3:
                original=db.execute('SELECT * FROM approvals WHERE id=?',(fields['approval_to_revoke_id'],)).fetchone()
                if not original or original['request_id']!=row['request_id']:
                    fail('APPROVAL_NOT_FOUND',404)
                if original['status']=='CONSUMED':
                    fail('DEPLOYMENT_ALREADY_STARTED',409)
                if original['status']!='ISSUED' or hashlib.sha256(original['descriptor']).hexdigest()!=fields['original_descriptor_hash']:
                    fail('APPROVAL_UNAVAILABLE',409)
                signing_input=proof_input if is_v3 else wire.signing_input(bytes(row['descriptor']),counter_value)
                try:
                    wire.verify(bytes(card['public_key']),signature,signing_input)
                except (ValueError,InvalidSignature):
                    fail('SIGNATURE_INVALID',400)
                last=db.execute('SELECT last_counter FROM card_signing_counters WHERE card_id=?',(card['id'],)).fetchone()
                if not is_v3 and last and counter<=bytes(last[0]):
                    fail('SIGN_COUNTER_REPLAY',409)
                db.execute('INSERT INTO revocations VALUES(?,?,?,?,?,?,?,?,?)',
                           (row['approval_id'],challenge_id,original['id'],card['id'],row['descriptor'],signing_input,signature,counter,now()))
                db.execute('INSERT INTO card_signing_counters VALUES(?,?) ON CONFLICT(card_id) DO UPDATE SET last_counter=excluded.last_counter WHERE card_signing_counters.last_counter<excluded.last_counter',(card['id'],counter))
                db.execute("UPDATE approvals SET status='REVOKED' WHERE id=?",(original['id'],))
                db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='APPROVAL_REVOKED' WHERE approval_id=? AND status='PREPARED'",(now(),original['id']))
                db.execute("UPDATE decision_challenges SET status='COMPLETED' WHERE id=?",(challenge_id,))
                audit(db,user,'APPROVAL_SIGNED_REVOCATION',original['id'],request,{'revocation_id':row['approval_id'],'reason_hash':fields['reason_hash']})
                return revocation_result(db.execute('SELECT * FROM revocations WHERE challenge_id=?',(challenge_id,)).fetchone())
            if release_row['status'] != 'PENDING_APPROVAL':
                fail('REQUEST_STATE_INVALID', 409)
            check_rollback_base(db,release_row)
            checked_artifact(artifact(db, release_row['artifact_id']))
            policy = db.execute('SELECT * FROM apk_policies WHERE project_id=?', (release_row['project_id'],)).fetchone()
            if not policy or policy['package_name'] != fields['package_name'] or policy['certificate_sha256'] != fields['apk_certificate_sha256']:
                fail('APK_POLICY_MISMATCH', 409)
            signing_input = proof_input if is_v3 else wire.signing_input(bytes(row['descriptor']), counter_value)
            try:
                wire.verify(bytes(card['public_key']), signature, signing_input)
            except (ValueError, InvalidSignature):
                fail('SIGNATURE_INVALID', 400)
            last = db.execute('SELECT last_counter FROM card_signing_counters WHERE card_id=?', (card['id'],)).fetchone()
            if not is_v3 and last and counter <= bytes(last['last_counter']):
                fail('SIGN_COUNTER_REPLAY', 409)
            data = body.model_dump() | {'challenge_id': challenge_id}
            idempotency(db, user, 'complete', idempotency_key, data)
            db.execute('INSERT INTO approvals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (row['approval_id'], challenge_id, row['request_id'], row['revision'], row['descriptor'],
                        signing_input, signature, card['id'], card['key_version'], counter, now(), fields['expires_at'], 'ISSUED'))
            db.execute('INSERT INTO card_signing_counters VALUES(?,?) ON CONFLICT(card_id) DO UPDATE SET last_counter=excluded.last_counter WHERE card_signing_counters.last_counter<excluded.last_counter',
                       (card['id'], counter))
            db.execute("UPDATE decision_challenges SET status='COMPLETED' WHERE id=?", (challenge_id,))
            db.execute("UPDATE decision_challenges SET status='INVALIDATED' WHERE request_id=? AND status='PENDING'", (row['request_id'],))
            db.execute("UPDATE release_requests SET status='APPROVED',updated_at=? WHERE id=?", (now(), row['request_id']))
            result = approval_result(db, db.execute('SELECT * FROM approvals WHERE id=?', (row['approval_id'],)).fetchone())
            idempotency(db, user, 'complete', idempotency_key, data, {'id': result['id']})
            audit(db, user, 'APPROVAL_ISSUED', row['approval_id'], request,
                  {'descriptor_hash': row['descriptor_hash'], 'sign_counter': body.sign_counter})
        return result

    @app.get('/approvals/{approval_id}', response_model=ApprovalResponse)
    def get_approval(approval_id: str, user=Depends(current)):
        with store.connect() as db:
            row = db.execute('SELECT * FROM approvals WHERE id=?', (approval_id,)).fetchone()
            if not row:
                fail('APPROVAL_NOT_FOUND', 404)
            membership(db, user, release(db, row['request_id'])['project_id'])
            return approval_result(db, row)

    @app.get('/release-requests/{request_id}/approvals', response_model=list[ApprovalResponse])
    def request_approvals(request_id: str, user=Depends(current)):
        with store.connect() as db:
            membership(db, user, release(db, request_id)['project_id'])
            return [approval_result(db, row) for row in db.execute('SELECT * FROM approvals WHERE request_id=? ORDER BY received_at', (request_id,))]

    from .deployments import install_routes as install_deployments
    install_deployments(app,store,current,admin,{
        'membership':membership,'release':release,'artifact':artifact,'checked_artifact':checked_artifact,
        'approval_result':approval_result,'idempotency':idempotency,'audit':audit,
    })
