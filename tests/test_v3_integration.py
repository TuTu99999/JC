"""Backend/bridge V3 integration, real applet with isolated database and authority."""
import base64
import json
import shutil
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException

from releasepass.backend import create_app
from releasepass.bootstrap import bootstrap
from releasepass.bridge import create_bridge
from releasepass import protocol as wire
from releasepass.runner import verify_bundle
from .card_harness import AppletHarness,ROOT
from .test_card_v3 import png
from .test_phase34 import PROFILE
from .test_releases import prepare_project,idem


@pytest.fixture
def integrated(tmp_path,monkeypatch):
    monkeypatch.setenv('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card-v3'))
    bootstrap(tmp_path);shutil.copyfile(ROOT/'data/backend-key.pem',tmp_path/'backend-key.pem')
    backend=create_app(tmp_path);transport=AppletHarness(auto_authorize=False)
    try:
        with TestClient(backend) as api:
            credentials=json.loads((tmp_path/'demo-credentials.json').read_text())
            tokens={}
            for name in ('admin','developer','approver','operator','auditor'):
                r=api.post('/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']})
                assert r.status_code==200;tokens[name]={'Authorization':'Bearer '+r.json()['access_token']}
            apk,draft=prepare_project((api,backend,credentials,tokens))
            bridge=create_bridge(tmp_path,transport=transport,backend_client=api)
            with TestClient(bridge) as local:
                pairing={'X-Bridge-Token':(tmp_path/'bridge-token.txt').read_text().strip()}
                admin=tokens['admin']|pairing;owner=tokens['approver']|pairing
                reader={'reader':transport.readers()[0]}
                assert local.post('/connect',headers=admin,json=reader).status_code==200
                enrollment=local.post('/enrollments/prepare',headers=admin,json={'user_id':credentials['accounts']['approver']['id']}).json()
                r=local.post('/enrollments/personalize',headers=admin,json={'enrollment_id':enrollment['id'],'pin':'123456','profile':PROFILE|{'job_title':'Manager'}})
                assert r.status_code==200,r.text
                card=r.json();assert local.post('/connect',headers=owner,json=reader).status_code==200
                assert local.post('/verify-pin',headers=owner,json={'pin':'123456'}).json()['verified']
                yield api,local,backend,tokens,owner,card,draft,transport
    finally:transport.close()


def grant(api,tokens,card,amount='3',key=None):
    return api.post(f"/cards/{card['id']}/quota-grants",headers=idem(tokens['admin'],key),json={'amount':amount,'reason':'Demo approved signing allowance'})


def challenge(api,tokens,card,draft):
    request=api.post('/release-requests',headers=idem(tokens['developer']),json=draft).json()
    r=api.post(f"/release-requests/{request['id']}/submit",headers=idem(tokens['developer']),json={'revision':1});assert r.status_code==200,r.text
    r=api.post(f"/release-requests/{request['id']}/signing-challenges",headers=idem(tokens['approver']),json={'revision':1,'card_id':card['id']})
    assert r.status_code==201,r.text
    return r.json()


@pytest.mark.skip(reason='Giao thức cũ: hạn mức (quota) đã bỏ khỏi applet hiện tại')
def test_v3_profile_quota_sign_replay_revoke_archive_and_runner(integrated):
    api,local,backend,tokens,owner,card,draft,transport=integrated
    assert local.get('/capabilities',headers=owner).json()['applet_version']==3
    assert local.get('/profile',headers=owner).json()['profile']['job_title']=='Manager'
    assert local.post('/profile/sync',headers=owner).status_code==200
    image=png(2100)
    r=local.post('/profile/photo',headers=owner,json={'mime_type':'image/png','image_base64':base64.b64encode(image).decode()})
    assert r.status_code==200,r.text
    assert base64.b64decode(local.get('/profile/photo',headers=owner).json()['image_base64'])==image
    key=str(uuid.uuid4());g=grant(api,tokens,card,key=key)
    assert g.status_code==200,g.text;g=g.json()
    assert grant(api,tokens,card,key=key).json()['id']==g['id']
    assert grant(api,tokens,card,'4',key).status_code==409
    assert api.post(f"/cards/{card['id']}/quota-grants",headers=idem(tokens['developer']),json={'amount':'3','reason':'Unauthorized'}).status_code==403
    body={'grant_id':g['id'],'pin':'123456'}
    r=local.post('/quota/claim',headers=owner,json=body);assert r.status_code==200,r.text
    assert r.json()['balance']=='3'
    assert local.post('/quota/claim',headers=owner,json=body).json()['already_accepted']
    assert local.get('/quota',headers=owner).json()['sign_counter']=='1'
    c=challenge(api,tokens,card,draft);assert c['descriptor']['schema_version']==2
    body={'challenge_id':c['id'],'pin':'123456'}
    signed=local.post('/decisions/sign',headers=owner,json=body);assert signed.status_code==200,signed.text
    result=signed.json();approval=result['approval']
    assert result['receipt']['balance_after']=='2'
    again=local.post('/decisions/sign',headers=owner,json=body);assert again.status_code==200,again.text
    assert again.json()['approval']['id']==approval['id']
    assert local.get('/quota',headers=owner).json()['balance']=='2'
    runner=api.post('/runners',headers=idem(tokens['admin']),json={'name':'V3 test runner'}).json()
    api.post(f"/devices/{draft['device_id']}/runner",headers=tokens['admin'],json={'runner_id':runner['id']})
    job=api.post('/deployments/prepare',headers=idem(tokens['operator']),json={'approval_id':approval['id'],'runner_id':runner['id']})
    assert job.status_code==201,job.text
    bundle=api.get(f"/runner/jobs/{job.json()['id']}",headers={'Authorization':'Bearer '+runner['token']})
    assert bundle.status_code==200,bundle.text
    verify_bundle(bundle.json(),ROOT/'build/apks/releasepass-capability-v1.apk')
    revoke=api.post(f"/approvals/{approval['id']}/revocation-challenges",headers=idem(tokens['approver']),json={'card_id':card['id'],'reason':'V3 signed cancellation'})
    assert revoke.status_code==201,revoke.text
    r=local.post('/decisions/sign',headers=owner,json={'challenge_id':revoke.json()['id'],'pin':'123456'})
    assert r.status_code==200,r.text
    assert r.json()['approval']['kind']=='REVOCATION' and local.get('/quota',headers=owner).json()['balance']=='2'
    assert local.post('/receipts/archive',headers=owner).json()['archived']==3
    assert local.get('/storage',headers=owner).json()['receipt_count']==0
    rows=api.get(f"/cards/{card['id']}/receipt-archives",headers=tokens['approver']).json()['receipts']
    assert len(rows)==3 and rows[0]['kind']=='GRANT_RECEIVED'
    assert local.post('/change-pin',headers=owner,json={'old_pin':'123456','new_pin':'654321'}).status_code==200
    assert local.post('/connect',headers=owner,json={'reader':transport.readers()[0]}).status_code==200
    assert local.post('/verify-pin',headers=owner,json={'pin':'654321'}).status_code==200
    assert base64.b64decode(local.get('/profile/photo',headers=owner).json()['image_base64'])==image
    assert local.get('/quota',headers=owner).json()['balance']=='2'


@pytest.mark.skip(reason='Giao thức cũ: hạn mức (quota) đã bỏ khỏi applet hiện tại')
def test_v3_receipt_loss_reconciles_without_credit_or_spend_twice(integrated):
    api,local,backend,tokens,owner,card,draft,transport=integrated
    g=grant(api,tokens,card).json();original=api.request
    def failing(method,url,*args,**kw):
        if str(url).endswith('/quota-receipts'):raise __import__('httpx').ConnectError('test response loss')
        return original(method,url,*args,**kw)
    with patch.object(api,'request',side_effect=failing):
        r=local.post('/quota/claim',headers=owner,json={'grant_id':g['id'],'pin':'123456'})
        assert r.status_code==503,r.text
    assert local.post('/quota/reconcile',headers=owner).json()['balance']=='3'
    assert local.post('/quota/claim',headers=owner,json={'grant_id':g['id'],'pin':'123456'}).json()['already_accepted']
    c=challenge(api,tokens,card,draft)
    body={'challenge_id':c['id'],'pin':'123456'}
    with patch.object(api,'request',side_effect=failing):
        r=local.post('/decisions/sign',headers=owner,json=body);assert r.status_code==503,r.text
    r=local.post('/decisions/sign',headers=owner,json=body);assert r.status_code==200,r.text
    assert local.get('/quota',headers=owner).json()['balance']=='2'
    transactions=api.get(f"/cards/{card['id']}/quota-transactions",headers=tokens['approver']).json()['transactions']
    assert len(transactions)==2


@pytest.mark.skip(reason='Giao thức cũ: hạn mức (quota) đã bỏ khỏi applet hiện tại')
def test_v3_bad_signature_wrong_owner_and_rollbacked_state_blocked(integrated):
    api,local,backend,tokens,owner,card,draft,transport=integrated
    g=grant(api,tokens,card).json()
    r=local.post('/quota/claim',headers=owner,json={'grant_id':g['id'],'pin':'123456'});assert r.status_code==200,r.text
    raw=r.json()['receipt']['receipt_hex'];bad=raw[:-2]+('00' if raw[-2:]!='00' else '01')
    url=f"/cards/{card['id']}/quota-receipts"
    assert api.post(url,headers=tokens['approver'],json={'receipt_hex':bad}).status_code==400
    assert api.post(url,headers=tokens['developer'],json={'receipt_hex':raw}).status_code==403
    assert api.get(f"/cards/{card['id']}/quota",headers=tokens['auditor']).status_code==403
    # A DB rollback must not silently accept the current card balance as truth.
    from releasepass.quota import save_state
    with backend.state.store.connect(write=True) as db:save_state(db,backend.state.store,card['id'],{'balance':'0','sequence':'0','counter':'0'})
    r=local.get('/quota',headers=owner)
    assert r.status_code==409 and r.json()['detail']['code']=='QUOTA_RECONCILIATION_REQUIRED'
