"""Transactional one-use deployment authorization and runner-only execution evidence."""
import csv
import io
import secrets
import sqlite3
import uuid
from typing import Literal

from fastapi import Depends, Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .releases import Body
from .store import now, token_digest
from .card_keys import require_usable_key, expire_due_keys, public_lifetime
from .pin_policy import require_current_pin, expire_due_pins, pin_status


class Runner(Body):
    name: str = Field(min_length=1,max_length=120)


class BindRunner(Body):
    runner_id: uuid.UUID


class Prepare(Body):
    approval_id: uuid.UUID
    runner_id: uuid.UUID


class Report(Body):
    status: str = Field(pattern=r'^(SUCCEEDED|FAILED|UNKNOWN)$')
    actual_sha256: str | None = Field(default=None,pattern=r'^[0-9a-f]{64}$')
    actual_version: str | None = Field(default=None,pattern=r'^[1-9][0-9]{0,18}$')
    detail: str = Field(default='',max_length=1000)


class Reason(Body):
    reason: str = Field(min_length=3,max_length=500)


class DeploymentResponse(BaseModel):
    id: str
    approval_id: str
    request_id: str
    device_id: str
    runner_id: str
    operator_id: str
    status: Literal['PREPARED','STARTED','SUCCEEDED','FAILED','UNKNOWN','CANCELLED']
    prepared_at: int
    prepare_expires_at: int
    started_at: int | None
    finished_at: int | None
    observed_hash: str | None
    observed_version: str | None
    detail: str | None
    expected_current_id: str | None


class RunnerBundleResponse(BaseModel):
    deployment: DeploymentResponse
    approval: dict
    artifact: dict
    device: dict
    card_public_key_hex: str
    card_key_version: int
    card_status: str
    card_key_expires_at: int
    card_key_status: str
    card_pin_expires_at: int
    card_pin_status: str
    expected_current_artifact: dict | None


def install_routes(app,store,current,admin,helpers):
    membership=helpers['membership']
    release=helpers['release']
    artifact=helpers['artifact']
    checked_artifact=helpers['checked_artifact']
    approval_result=helpers['approval_result']
    idempotency=helpers['idempotency']
    audit=helpers['audit']

    def fail(code,status=409):
        raise HTTPException(status,detail={'code':code})

    def runner_auth(request: Request):
        value=request.headers.get('Authorization','')
        if not value.startswith('Bearer '):
            fail('RUNNER_AUTH_REQUIRED',401)
        with store.connect() as db:
            row=db.execute('SELECT * FROM runners WHERE token_digest=? AND active=1',(token_digest(value[7:]),)).fetchone()
        if not row:
            fail('RUNNER_AUTH_INVALID',401)
        expire_due_keys(store)
        expire_due_pins(store)
        return dict(row)

    def deployment(db,deployment_id):
        row=db.execute('SELECT * FROM deployments WHERE id=?',(deployment_id,)).fetchone()
        if not row:
            fail('DEPLOYMENT_NOT_FOUND',404)
        return dict(row)

    def live_approval(db,approval_id):
        row=db.execute('SELECT * FROM approvals WHERE id=?',(approval_id,)).fetchone()
        if not row:
            fail('APPROVAL_NOT_FOUND',404)
        card = db.execute('SELECT * FROM cards WHERE id=?', (row['card_id'],)).fetchone()
        require_usable_key(card)
        require_current_pin(card)
        view=approval_result(db,row)
        if not view['effective']:
            fail('APPROVAL_'+view['status'])
        request=release(db,row['request_id'])
        checked_artifact(artifact(db,request['artifact_id']))
        policy=db.execute('SELECT * FROM apk_policies WHERE project_id=?',(request['project_id'],)).fetchone()
        fields=view['descriptor']
        if not policy or policy['package_name']!=fields['package_name'] or policy['certificate_sha256']!=fields['apk_certificate_sha256']:
            fail('APK_POLICY_MISMATCH')
        if request['revision']!=row['revision'] or request['status']!='APPROVED':
            fail('VERSION_CONFLICT')
        return view,request

    def check_current(db,job):
        row=db.execute('SELECT deployment_id FROM device_state WHERE device_id=?',(job['device_id'],)).fetchone()
        actual=row[0] if row else None
        if actual!=job['expected_current_id']:
            fail('VERSION_CONFLICT')

    def bundle(db,job):
        request=release(db,job['request_id'])
        approval=db.execute('SELECT * FROM approvals WHERE id=?',(job['approval_id'],)).fetchone()
        card=db.execute('SELECT * FROM cards WHERE id=?',(approval['card_id'],)).fetchone()
        historical_key=db.execute('SELECT * FROM card_key_history WHERE card_id=? AND key_version=?',(approval['card_id'],approval['key_version'])).fetchone()
        device=dict(db.execute('SELECT * FROM devices WHERE id=?',(job['device_id'],)).fetchone())
        view=approval_result(db,approval)
        previous=None
        if job['expected_current_id']:
            old=deployment(db,job['expected_current_id'])
            previous=dict(artifact(db,release(db,old['request_id'])['artifact_id']))
        return {'deployment':job,'approval':view,'artifact':dict(artifact(db,request['artifact_id'])),
                'device':device,'card_public_key_hex':bytes(historical_key['public_key']).hex(),
                'card_key_version':approval['key_version'],'card_status':card['status'],
                'card_key_expires_at':card['key_expires_at'],'card_key_status':public_lifetime(card)['key_status'],
                'card_pin_expires_at':card['pin_expires_at'],'card_pin_status':pin_status(card),
                'expected_current_artifact':previous}

    @app.post('/runners',status_code=201)
    def create_runner(body: Runner,request: Request,
                      idempotency_key: str=Header(min_length=8,max_length=128),user=Depends(admin)):
        with store.connect(write=True) as db:
            existing=idempotency(db,user,'runner',idempotency_key,body.model_dump())
            if existing:
                return existing
            runner_id=str(uuid.uuid4())
            token=secrets.token_urlsafe(32)
            db.execute('INSERT INTO runners VALUES(?,?,?,1)',(runner_id,body.name,token_digest(token)))
            result={'id':runner_id,'name':body.name,'token':token}
            # Store only the token digest. Retry cannot redisclose a persistent credential.
            idempotency(db,user,'runner',idempotency_key,body.model_dump(),{'id':runner_id,'name':body.name,'token_returned_once':True})
            audit(db,user,'RUNNER_REGISTERED',runner_id,request)
        return result

    @app.post('/devices/{device_id}/runner')
    def bind_runner(device_id: str,body: BindRunner,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            if not db.execute('SELECT 1 FROM runners WHERE id=? AND active=1',(str(body.runner_id),)).fetchone():
                fail('RUNNER_NOT_FOUND',404)
            if not db.execute('SELECT 1 FROM devices WHERE id=?',(device_id,)).fetchone():
                fail('DEVICE_NOT_FOUND',404)
            if db.execute("SELECT 1 FROM deployments WHERE device_id=? AND status IN ('PREPARED','STARTED','UNKNOWN')",(device_id,)).fetchone():
                fail('DEVICE_BUSY')
            db.execute('UPDATE devices SET runner_id=? WHERE id=?',(str(body.runner_id),device_id))
            audit(db,user,'DEVICE_RUNNER_BOUND',device_id,request,{'runner_id':str(body.runner_id)})
        return {'device_id':device_id,'runner_id':str(body.runner_id)}

    @app.post('/deployments/prepare',status_code=201,response_model=DeploymentResponse)
    def prepare(body: Prepare,request: Request,
                idempotency_key: str=Header(min_length=8,max_length=128),user=Depends(current)):
        data=body.model_dump(mode='json')
        with store.connect(write=True) as db:
            approval_row=db.execute('SELECT * FROM approvals WHERE id=?',(str(body.approval_id),)).fetchone()
            if not approval_row:
                fail('APPROVAL_NOT_FOUND',404)
            release_row=release(db,approval_row['request_id'])
            membership(db,user,release_row['project_id'],'OPERATOR')
            existing=idempotency(db,user,'prepare',idempotency_key,data)
            if existing:
                return deployment(db,existing['id'])
            approval,release_row=live_approval(db,str(body.approval_id))
            device=db.execute('SELECT * FROM devices WHERE id=?',(release_row['device_id'],)).fetchone()
            runner=db.execute('SELECT * FROM runners WHERE id=? AND active=1',(str(body.runner_id),)).fetchone()
            if not runner or device['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH')
            previous=db.execute('SELECT * FROM deployments WHERE approval_id=?',(str(body.approval_id),)).fetchone()
            if previous:
                if previous['runner_id']!=runner['id'] or previous['operator_id']!=user['id']:
                    fail('DEPLOYMENT_OWNER_MISMATCH',403)
                idempotency(db,user,'prepare',idempotency_key,data,{'id':previous['id']})
                return dict(previous)
            db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='PREPARE_EXPIRED' WHERE device_id=? AND status='PREPARED' AND prepare_expires_at<=?",(now(),device['id'],now()))
            current_state=db.execute('SELECT deployment_id FROM device_state WHERE device_id=?',(device['id'],)).fetchone()
            current_id=current_state[0] if current_state else None
            if release_row['action']==2 and current_id!=release_row['from_deployment_id']:
                fail('VERSION_CONFLICT')
            job_id=str(uuid.uuid4())
            try:
                db.execute('INSERT INTO deployments(id,approval_id,request_id,device_id,runner_id,operator_id,status,prepared_at,prepare_expires_at,expected_current_id) VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (job_id,approval['id'],release_row['id'],device['id'],runner['id'],user['id'],'PREPARED',now(),now()+300,current_id))
            except sqlite3.IntegrityError:
                fail('DEVICE_BUSY')
            result=deployment(db,job_id)
            idempotency(db,user,'prepare',idempotency_key,data,{'id':job_id})
            audit(db,user,'DEPLOYMENT_PREPARED',job_id,request)
        return result

    @app.get('/deployments/{deployment_id}',response_model=DeploymentResponse)
    def get_deployment(deployment_id: str,user=Depends(current)):
        with store.connect() as db:
            job=deployment(db,deployment_id)
            membership(db,user,release(db,job['request_id'])['project_id'])
            return job

    @app.get('/runner/jobs/{deployment_id}',response_model=RunnerBundleResponse)
    def runner_job(deployment_id: str,runner=Depends(runner_auth)):
        with store.connect() as db:
            job=deployment(db,deployment_id)
            if job['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH',403)
            return bundle(db,job)

    @app.get('/runner/jobs/{deployment_id}/artifact')
    def runner_artifact(deployment_id: str,runner=Depends(runner_auth)):
        from fastapi.responses import FileResponse
        with store.connect() as db:
            job=deployment(db,deployment_id)
            if job['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH',403)
            row=artifact(db,release(db,job['request_id'])['artifact_id'])
            return FileResponse(checked_artifact(row),media_type='application/octet-stream')

    @app.post('/runner/jobs/{deployment_id}/commit',response_model=RunnerBundleResponse)
    def commit(deployment_id: str,request: Request,runner=Depends(runner_auth)):
        with store.connect(write=True) as db:
            job=deployment(db,deployment_id)
            if job['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH',403)
            if job['status']!='PREPARED':
                fail('DEPLOYMENT_ALREADY_STARTED')
            if job['prepare_expires_at']<=now():
                fail('PREPARE_EXPIRED')
            _,release_row=live_approval(db,job['approval_id'])
            operator=db.execute('SELECT * FROM users WHERE id=? AND active=1',(job['operator_id'],)).fetchone()
            if not operator:
                fail('OPERATOR_INACTIVE',403)
            membership(db,dict(operator),release_row['project_id'],'OPERATOR')
            device=db.execute('SELECT * FROM devices WHERE id=?',(job['device_id'],)).fetchone()
            if device['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH')
            check_current(db,job)
            db.execute("UPDATE approvals SET status='CONSUMED' WHERE id=? AND status='ISSUED'",(job['approval_id'],))
            db.execute("UPDATE deployments SET status='STARTED',started_at=? WHERE id=?",(now(),deployment_id))
            store.audit(db,None,'DEPLOYMENT_STARTED',deployment_id,{'runner_id':runner['id']},request.state.correlation_id)
            return bundle(db,deployment(db,deployment_id))

    @app.post('/runner/jobs/{deployment_id}/report',response_model=DeploymentResponse)
    def report(deployment_id: str,body: Report,request: Request,runner=Depends(runner_auth)):
        with store.connect(write=True) as db:
            job=deployment(db,deployment_id)
            if job['runner_id']!=runner['id']:
                fail('RUNNER_TARGET_MISMATCH',403)
            if job['status'] not in ('STARTED','UNKNOWN'):
                if (job['status']==body.status and job['observed_hash']==body.actual_sha256
                        and job['observed_version']==body.actual_version):return job
                fail('DEPLOYMENT_REPORT_CONFLICT')
            row=artifact(db,release(db,job['request_id'])['artifact_id'])
            if body.status=='SUCCEEDED':
                if body.actual_sha256!=row['sha256'] or body.actual_version!=str(row['version_code']):
                    fail('DEPLOYMENT_EVIDENCE_MISMATCH')
                check_current(db,job)
                db.execute('INSERT INTO device_state VALUES(?,?) ON CONFLICT(device_id) DO UPDATE SET deployment_id=excluded.deployment_id',(job['device_id'],deployment_id))
            db.execute('UPDATE deployments SET status=?,finished_at=?,observed_hash=?,observed_version=?,detail=? WHERE id=?',
                       (body.status,None if body.status=='UNKNOWN' else now(),body.actual_sha256,body.actual_version,
                        store.seal('deployments','detail',(deployment_id,),body.detail),deployment_id))
            store.audit(db,None,'DEPLOYMENT_'+body.status,deployment_id,{'runner_id':runner['id']},request.state.correlation_id)
            return deployment(db,deployment_id)

    @app.post('/deployments/{deployment_id}/mark-unknown',response_model=DeploymentResponse)
    def mark_unknown(deployment_id: str,body: Reason,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            job=deployment(db,deployment_id)
            if job['status'] not in ('STARTED','UNKNOWN'):
                fail('DEPLOYMENT_STATE_INVALID')
            db.execute("UPDATE deployments SET status='UNKNOWN',detail=? WHERE id=?",(store.seal('deployments','detail',(deployment_id,),body.reason),deployment_id))
            audit(db,user,'DEPLOYMENT_UNKNOWN',deployment_id,request,body.model_dump())
            return deployment(db,deployment_id)

    @app.post('/approvals/{approval_id}/emergency-revoke')
    def emergency_revoke(approval_id: str,body: Reason,request: Request,user=Depends(admin)):
        with store.connect(write=True) as db:
            row=db.execute('SELECT * FROM approvals WHERE id=?',(approval_id,)).fetchone()
            if not row:
                fail('APPROVAL_NOT_FOUND',404)
            if row['status']=='CONSUMED':
                fail('DEPLOYMENT_ALREADY_STARTED')
            if row['status']=='ISSUED':
                db.execute("UPDATE approvals SET status='REVOKED' WHERE id=?",(approval_id,))
                db.execute("UPDATE deployments SET status='CANCELLED',finished_at=?,detail='APPROVAL_REVOKED' WHERE approval_id=? AND status='PREPARED'",(now(),approval_id))
                audit(db,user,'APPROVAL_EMERGENCY_REVOKED',approval_id,request,body.model_dump())
            return approval_result(db,db.execute('SELECT * FROM approvals WHERE id=?',(approval_id,)).fetchone())

    @app.get('/devices/{device_id}/deployments')
    def history(device_id: str,user=Depends(current)):
        with store.connect() as db:
            device=db.execute('SELECT d.*,e.project_id FROM devices d JOIN environments e ON e.id=d.environment_id WHERE d.id=?',(device_id,)).fetchone()
            if not device:
                fail('DEVICE_NOT_FOUND',404)
            membership(db,user,device['project_id'])
            current_state=db.execute('SELECT deployment_id FROM device_state WHERE device_id=?',(device_id,)).fetchone()
            return {'current_deployment_id':current_state[0] if current_state else None,
                    'deployments':[dict(row) for row in db.execute('SELECT * FROM deployments WHERE device_id=? ORDER BY prepared_at DESC',(device_id,))]}

    @app.get('/projects/{project_id}/history')
    def project_history(project_id: str,user=Depends(current)):
        with store.connect() as db:
            membership(db,user,project_id)
            requests=[dict(row) for row in db.execute('SELECT * FROM release_requests WHERE project_id=? ORDER BY created_at',(project_id,))]
            approvals=[approval_result(db,row) for row in db.execute('SELECT a.* FROM approvals a JOIN release_requests r ON r.id=a.request_id WHERE r.project_id=?',(project_id,))]
            jobs=[dict(row) for row in db.execute('SELECT d.* FROM deployments d JOIN release_requests r ON r.id=d.request_id WHERE r.project_id=?',(project_id,))]
            events=[dict(row) for row in db.execute('SELECT v.id,v.approval_id,v.card_id,v.created_at FROM revocations v JOIN approvals a ON a.id=v.approval_id JOIN release_requests r ON r.id=a.request_id WHERE r.project_id=?',(project_id,))]
            return {'requests':requests,'approvals':approvals,'deployments':jobs,'revocations':events}

    @app.get('/projects/{project_id}/history.csv')
    def export(project_id: str,user=Depends(current)):
        result=project_history(project_id,user)
        output=io.StringIO()
        writer=csv.writer(output)
        writer.writerow(['deployment_id','request_id','approval_id','device_id','runner_id','status','sha256','version'])
        for job in result['deployments']:
            writer.writerow([job['id'],job['request_id'],job['approval_id'],job['device_id'],job['runner_id'],job['status'],job['observed_hash'],job['observed_version']])
        return Response(output.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="releasepass-history.csv"'})
