import concurrent.futures
from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import patch
import uuid

import httpx
import pytest

from releasepass.runner import LocalRunner, verify_bundle, read_locked
from releasepass.store import now
from .test_releases import prepared, idem, submitted, challenge, proof
from .card_harness import ROOT


def issue(prepared, counter=1):
    (client,_,_,tokens),_,_,_,key=prepared
    row=submitted(prepared)
    signed=challenge(prepared,row)
    result=client.post(f"/signing-challenges/{signed['id']}/complete",headers=idem(tokens['approver']),json=proof(signed,key,counter))
    assert result.status_code==200,result.text
    return result.json()


def register_and_prepare(prepared,approval):
    (client,_,_,tokens),_,draft,_,_=prepared
    result=client.post('/runners',headers=idem(tokens['admin']),json={'name':'Fixture runner'})
    assert result.status_code==201,result.text
    runner=result.json();rh={'Authorization':'Bearer '+runner['token']}
    bound=client.post(f"/devices/{draft['device_id']}/runner",headers=tokens['admin'],json={'runner_id':runner['id']})
    assert bound.status_code==200,bound.text
    result=client.post('/deployments/prepare',headers=idem(tokens['operator']),
                       json={'approval_id':approval['id'],'runner_id':runner['id']})
    assert result.status_code==201,result.text
    return result.json(),runner,rh


def test_concurrent_commit_consumes_once_and_idempotent_reports(prepared):
    (client,app,_,tokens),artifact,_,_,_=prepared
    approval=issue(prepared);job,_,rh=register_and_prepare(prepared,approval)
    def commit(_):return client.post(f"/runner/jobs/{job['id']}/commit",headers=rh)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(commit,range(2)))
    assert sorted(response.status_code for response in results)==[200,409]
    assert client.get(f"/approvals/{approval['id']}",headers=tokens['operator']).json()['status']=='CONSUMED'
    bad=client.post(f"/runner/jobs/{job['id']}/report",headers=rh,json={'status':'SUCCEEDED','actual_sha256':'00'*32,'actual_version':'1'})
    assert bad.status_code==409
    evidence={'status':'SUCCEEDED','actual_sha256':artifact['sha256'],'actual_version':str(artifact['version_code'])}
    result=client.post(f"/runner/jobs/{job['id']}/report",headers=rh,json=evidence)
    assert result.status_code==200,result.text
    assert client.post(f"/runner/jobs/{job['id']}/report",headers=rh,json=evidence).status_code==200
    assert client.post(f"/runner/jobs/{job['id']}/report",headers=rh,json={'status':'FAILED'}).status_code==409
    with app.state.store.connect() as db:
        assert db.execute('SELECT deployment_id FROM device_state').fetchone()[0]==job['id']


def test_prepare_retry_after_commit_returns_same_job_without_new_consumption(prepared):
    (client,app,_,tokens),_,_,_,_=prepared
    approval=issue(prepared)
    (job,runner,rh)=register_and_prepare(prepared,approval)
    # Record an idempotency key against the already prepared job through normal entry point.
    headers=idem(tokens['operator'])
    body={'approval_id':approval['id'],'runner_id':runner['id']}
    response=client.post('/deployments/prepare',headers=headers,json=body)
    assert response.status_code==201 and response.json()['id']==job['id']
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code==200
    retried=client.post('/deployments/prepare',headers=headers,json=body)
    assert retried.status_code==201 and retried.json()['id']==job['id'],retried.text
    assert retried.json()['status']=='STARTED'
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM deployments').fetchone()[0]==1


@pytest.mark.parametrize('condition',['expired','revoked','offline-role','tampered'])
def test_commit_rechecks_approval_authority_and_real_file(prepared,condition):
    (client,app,creds,tokens),artifact,_,_,_=prepared
    approval=issue(prepared);job,_,rh=register_and_prepare(prepared,approval)
    if condition=='expired':
        with app.state.store.connect(write=True) as db:db.execute('UPDATE approvals SET expires_at=0')
    elif condition=='revoked':
        assert client.post(f"/approvals/{approval['id']}/emergency-revoke",headers=tokens['admin'],json={'reason':'Lab cancelled'}).status_code==200
    elif condition=='offline-role':
        assert client.delete(f"/projects/{creds['project_id']}/members/{creds['accounts']['operator']['id']}/OPERATOR",headers=tokens['admin']).status_code==200
    else:
        path=app.state.store.path.parent/'artifacts/blobs'/artifact['storage_key']
        value=bytearray(path.read_bytes());value[-1]^=1;path.write_bytes(value)
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code in (403,409)
    with app.state.store.connect() as db:
        assert db.execute('SELECT status FROM approvals').fetchone()[0]!='CONSUMED'


def test_emergency_revoke_races_commit_and_failed_install_never_restores_approval(prepared):
    (client,app,_,tokens),_,_,_,_=prepared
    approval=issue(prepared);job,_,rh=register_and_prepare(prepared,approval)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        committed=pool.submit(client.post,f"/runner/jobs/{job['id']}/commit",headers=rh)
        revoked=pool.submit(client.post,f"/approvals/{approval['id']}/emergency-revoke",headers=tokens['admin'],json={'reason':'Stop lab release'})
        result1,result2=committed.result(),revoked.result()
    assert sorted([result1.status_code,result2.status_code])==[200,409]
    with app.state.store.connect() as db:status=db.execute('SELECT status FROM approvals').fetchone()[0]
    if status=='CONSUMED':
        assert client.post(f"/runner/jobs/{job['id']}/report",headers=rh,json={'status':'FAILED','detail':'Installer rejected APK'}).status_code==200
        assert client.get(f"/approvals/{approval['id']}",headers=tokens['operator']).json()['status']=='CONSUMED'
    else:assert status=='REVOKED'


@pytest.mark.parametrize('operation',['remove-role','disable-user'])
def test_restoring_approver_does_not_revive_old_approval(prepared,operation):
    (client,_,creds,tokens),_,_,card,_=prepared
    approval=issue(prepared);job,_,rh=register_and_prepare(prepared,approval)
    user_id=card['user_id'];project_id=creds['project_id']
    if operation=='remove-role':
        assert client.delete(f'/projects/{project_id}/members/{user_id}/APPROVER',headers=tokens['admin']).status_code==200
        assert client.post(f'/projects/{project_id}/members',headers=tokens['admin'],json={'user_id':user_id,'role':'APPROVER'}).status_code==200
    else:
        assert client.post(f'/users/{user_id}/state',headers=tokens['admin'],json={'active':False}).status_code==200
        assert client.post(f'/users/{user_id}/state',headers=tokens['admin'],json={'active':True}).status_code==200
    result=client.get(f"/approvals/{approval['id']}",headers=tokens['operator'])
    assert result.status_code==200 and result.json()['status']=='REVOKED'
    assert client.get(f"/deployments/{job['id']}",headers=tokens['operator']).json()['status']=='CANCELLED'
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code==409


def test_signed_revocation_uses_distinct_descriptor_and_preserves_evidence(prepared):
    (client,app,_,tokens),_,_,card,key=prepared
    approval=issue(prepared)
    challenge_response=client.post(f"/approvals/{approval['id']}/revocation-challenges",headers=idem(tokens['approver']),
                                   json={'card_id':card['id'],'reason':'Wrong release target'})
    assert challenge_response.status_code==201,challenge_response.text
    signed=challenge_response.json()
    assert signed['descriptor']['action']==3
    assert signed['descriptor']['approval_to_revoke_id']==approval['id']
    url=f"/signing-challenges/{signed['id']}/complete"
    result=client.post(url,headers=idem(tokens['approver']),json=proof(signed,key,2))
    assert result.status_code==200,result.text
    assert result.json()['kind']=='REVOCATION'
    assert client.post(url,headers=idem(tokens['approver']),json=proof(signed,key,2)).status_code==409
    assert client.get(f"/approvals/{approval['id']}",headers=tokens['developer']).json()['status']=='REVOKED'
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM revocations').fetchone()[0]==1
        assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0]==1


def test_runner_independent_verifier_and_windows_staging_lock(prepared,tmp_path):
    (client,_,_,_),artifact,_,_,_=prepared
    approval=issue(prepared);job,_,rh=register_and_prepare(prepared,approval)
    bundle=client.get(f"/runner/jobs/{job['id']}",headers=rh).json()
    path=tmp_path/'artifact.apk';path.write_bytes((ROOT/'build/apks/releasepass-capability-v1.apk').read_bytes())
    assert verify_bundle(bundle,path)['apk_sha256']==artifact['sha256']
    with read_locked(path):
        with pytest.raises(OSError):path.write_bytes(b'changed')
        assert verify_bundle(bundle,path)
    path.write_bytes(path.read_bytes()+b'changed')
    with pytest.raises(ValueError,match='ARTIFACT_HASH_MISMATCH'):verify_bundle(bundle,path)


def test_runner_journal_recovers_without_second_install(prepared,tmp_path):
    (client,_,_,_),artifact,_,_,_=prepared
    approval=issue(prepared);job,runner,rh=register_and_prepare(prepared,approval)
    installs=[]
    observed={'value':None}
    class FakeAndroid:
        def __init__(self,*args):pass
        def observe(self,package):return observed['value']
        def install(self,path,rollback):
            installs.append(str(path));observed['value']={'sha256':artifact['sha256'],'version_code':str(artifact['version_code'])}
    def handler(request):
        return client.request(request.method,str(request.url).removeprefix('http://testserver'),
                              content=request.content,headers=rh|{'Content-Type':request.headers.get('Content-Type','application/json')})
    with httpx.Client(transport=httpx.MockTransport(handler),base_url='http://testserver') as network:
        local=LocalRunner(runner,tmp_path/'runner',client=network,android_factory=FakeAndroid)
        result=local.run(job['id'])
        assert result['status']=='SUCCEEDED' and len(installs)==1
        assert local.run(job['id'])['status']=='SUCCEEDED' and len(installs)==1


def test_runner_crash_after_commit_is_observed_without_install(prepared,tmp_path):
    (client,_,_,_),_,_,_,_=prepared
    approval=issue(prepared);job,runner,rh=register_and_prepare(prepared,approval)
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code==200
    class FakeAndroid:
        def __init__(self,*args):pass
        def observe(self,package):return None
        def install(self,*args):raise AssertionError('Install must never be retried')
    def handler(request):
        return client.request(request.method,str(request.url).removeprefix('http://testserver'),headers=rh|{'Content-Type':request.headers.get('Content-Type','application/json')},content=request.content)
    with httpx.Client(transport=httpx.MockTransport(handler),base_url='http://testserver') as network:
        local=LocalRunner(runner,tmp_path/'runner',client=network,android_factory=FakeAndroid)
        local.state(job['id'],'COMMIT_ATTEMPTED')
        assert local.run(job['id'])['status']=='UNKNOWN'
        assert local.run(job['id'])['status']=='UNKNOWN'


@pytest.mark.parametrize('server_committed',[False,True])
def test_runner_lost_commit_response_never_starts_install(prepared,tmp_path,server_committed):
    (client,_,_,_),_,_,_,_=prepared
    approval=issue(prepared);job,runner,rh=register_and_prepare(prepared,approval)
    installs=[]
    class FakeAndroid:
        def __init__(self,*args):pass
        def observe(self,package):return None
        def install(self,*args):installs.append(args)
    lost={'active':True}
    def handler(request):
        path=str(request.url).removeprefix('http://testserver')
        if path.endswith('/commit') and lost['active']:
            if server_committed:
                assert client.post(path,headers=rh).status_code==200
            raise httpx.ConnectError('Simulated response loss')
        return client.request(request.method,path,headers=rh|{'Content-Type':request.headers.get('Content-Type','application/json')},content=request.content)
    with httpx.Client(transport=httpx.MockTransport(handler),base_url='http://testserver') as network:
        local=LocalRunner(runner,tmp_path/'runner',client=network,android_factory=FakeAndroid)
        with pytest.raises(httpx.ConnectError):local.run(job['id'])
        assert not installs
        lost['active']=False
        if server_committed:
            assert local.run(job['id'])['status']=='UNKNOWN'
        else:
            with pytest.raises(RuntimeError,match='RUNNER_ATTEMPT_REQUIRES_REVIEW'):local.run(job['id'])
        assert not installs


def test_rollback_requires_new_signature_and_current_deployment_binding(prepared):
    (client,app,creds,tokens),first_artifact,draft,card,key=prepared
    first=issue(prepared)
    first_job,runner,rh=register_and_prepare(prepared,first)
    def finish(job,artifact):
        committed=client.post(f"/runner/jobs/{job['id']}/commit",headers=rh)
        assert committed.status_code==200,committed.text
        result=client.post(f"/runner/jobs/{job['id']}/report",headers=rh,
                           json={'status':'SUCCEEDED','actual_sha256':artifact['sha256'],'actual_version':str(artifact['version_code'])})
        assert result.status_code==200,result.text
    finish(first_job,first_artifact)
    uploaded=client.post('/artifacts',params={'project_id':creds['project_id']},
                         headers=idem(tokens['developer'])|{'Content-Type':'application/octet-stream'},
                         content=(ROOT/'build/apks/releasepass-capability-v2.apk').read_bytes())
    assert uploaded.status_code==201,uploaded.text
    second_artifact=uploaded.json()
    second_prepared=(prepared[0],second_artifact,draft|{'artifact_id':second_artifact['id']},card,key)
    second=issue(second_prepared,2)
    prepared_job=client.post('/deployments/prepare',headers=idem(tokens['operator']),json={'approval_id':second['id'],'runner_id':runner['id']})
    assert prepared_job.status_code==201,prepared_job.text
    second_job=prepared_job.json();finish(second_job,second_artifact)
    rollback=client.post('/rollback-requests',headers=idem(tokens['developer']),json={
        'target_deployment_id':first_job['id'],'approver_id':card['user_id'],'reason':'Return to known lab v1'})
    assert rollback.status_code==201,rollback.text
    row=rollback.json()
    assert row['action']==2 and row['from_deployment_id']==second_job['id']
    submitted_row=client.post(f"/release-requests/{row['id']}/submit",headers=idem(tokens['developer']),json={'revision':1}).json()
    signing=challenge(prepared,submitted_row)
    assert signing['descriptor']['action']==2
    assert signing['descriptor']['from_deployment_id']==second_job['id']
    result=client.post(f"/signing-challenges/{signing['id']}/complete",headers=idem(tokens['approver']),json=proof(signing,key,3))
    assert result.status_code==200,result.text
    rollback_approval=result.json()
    assert rollback_approval['id']!=first['id']
    job=client.post('/deployments/prepare',headers=idem(tokens['operator']),json={'approval_id':rollback_approval['id'],'runner_id':runner['id']}).json()
    # A change in the current deployment prevents committing a stale rollback.
    with app.state.store.connect(write=True) as db:
        db.execute('UPDATE device_state SET deployment_id=?',(first_job['id'],))
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code==409
    with app.state.store.connect(write=True) as db:
        db.execute('UPDATE device_state SET deployment_id=?',(second_job['id'],))
    finish(job,first_artifact)
    history=client.get(f"/devices/{draft['device_id']}/deployments",headers=tokens['auditor'])
    assert history.status_code==200 and history.json()['current_deployment_id']==job['id']
    export=client.get(f"/projects/{creds['project_id']}/history.csv",headers=tokens['auditor'])
    assert export.status_code==200 and job['id'] in export.text
    assert client.post('/deployments/prepare',headers=idem(tokens['operator']),json={'approval_id':first['id'],'runner_id':runner['id']}).status_code==409
