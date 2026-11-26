import json
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import httpx
import pytest

from releasepass import protocol as wire
from releasepass.backend import create_app
from releasepass.bootstrap import bootstrap
from releasepass.bridge import create_bridge
from releasepass.oracle_runtime import OracleRuntime
from releasepass.pcsc import checked
from releasepass.store import Store, now
from .card_harness import ROOT, AppletHarness, select
from .test_backend import enroll
from .test_deployments import issue, register_and_prepare
from .test_key_rotation import NativeTransport
from .test_oracle_phase34 import free_port
from .test_phase34 import secured_card, PROFILE, read_profile
from .test_releases import prepared, submitted, challenge, proof, idem, prepare_project


def test_partial_pin_policy_migration_preserves_existing_cycle(tmp_path):
    path=tmp_path/'partial.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE cards(id TEXT PRIMARY KEY,user_id TEXT,key_version INTEGER,public_key BLOB,fingerprint TEXT,status TEXT,issued_at INTEGER,revoked_at INTEGER,reason TEXT,pin_validity_days INTEGER NOT NULL DEFAULT 90)')
        db.execute('INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?,?)',('c','u',1,b'key','fingerprint','ACTIVE',100,None,None,90))
    Store(path)
    Store(path)
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT pin_validity_days,pin_changed_at,pin_expires_at,pin_generation FROM cards').fetchone()==(90,100,100+90*86400,0)


def test_pin_history_rejects_current_and_previous_pin_after_reset(secured_card):
    card, _, _, _ = secured_card
    assert card.transmit(wire.command(0x22, b'\x06123456\x06123456')) == bytes.fromhex('6A89')
    assert checked(card.transmit(wire.command(0x14))) == bytes(4)
    checked(card.transmit(wire.command(0x22,b'\x06123456\x06654321')))
    assert checked(card.transmit(wire.command(0x14))) == (1).to_bytes(4,'big')
    card.disconnect()
    card.connect(card.readers()[0])
    checked(select(card,wire.AID))
    assert card.transmit(wire.command(0x22,b'\x06654321\x06123456')) == bytes.fromhex('6A89')
    assert checked(card.transmit(wire.command(0x14))) == (1).to_bytes(4,'big')
    checked(card.transmit(wire.command(0x22,b'\x06654321\x06987654')))
    checked(card.transmit(wire.command(0x20,b'987654')))
    assert read_profile(card) == PROFILE
    assert checked(card.transmit(wire.command(0x14))) == (2).to_bytes(4,'big')


def test_pin_policy_admin_validation_notices_and_migration(api):
    client, app, _, tokens = api
    card, _, _, _ = enroll(api)
    assert card['pin_validity_days']==180 and card['pin_expires_at']==card['issued_at']+180*86400
    url=f"/cards/{card['id']}/pin-policy"
    assert client.post(url,headers=tokens['approver'],json={'pin_validity_days':7}).status_code==403
    for days in (0,366):
        assert client.post(url,headers=tokens['admin'],json={'pin_validity_days':days}).status_code==422
    changed=client.post(url,headers=tokens['admin'],json={'pin_validity_days':7}).json()
    assert changed['pin_status']=='EXPIRING' and changed['pin_days_remaining']==7
    assert len(client.get('/cards/pin-notices',headers=tokens['approver']).json())==1
    assert client.get('/cards/pin-notices',headers=tokens['developer']).json()==[]
    assert len(client.get('/cards/pin-notices',headers=tokens['admin']).json())==1
    later=client.post(url,headers=tokens['admin'],json={'pin_validity_days':180}).json()
    assert later['pin_expires_at']==changed['pin_expires_at']
    Store(app.state.store.path)
    with app.state.store.connect() as db:
        assert db.execute('SELECT pin_expires_at FROM cards').fetchone()[0]==changed['pin_expires_at']


def test_pin_expiry_blocks_inflight_signature_prepare_and_commit_but_keeps_history(prepared):
    (client, app, _, tokens), _, _, card, key = prepared
    approval=issue(prepared)
    job,runner,rh=register_and_prepare(prepared,approval)
    pending=challenge(prepared,submitted(prepared))
    signed=proof(pending,key,2)
    with app.state.store.connect(write=True) as db:
        db.execute('UPDATE cards SET pin_expires_at=? WHERE id=?',(now(),card['id']))
    for path,body,role in (
        (f"/cards/{card['id']}/auth-challenges",None,'approver'),
        (f"/release-requests/{pending['request_id']}/signing-challenges",{'revision':1,'card_id':card['id']},'approver'),
        (f"/signing-challenges/{pending['id']}/complete",signed,'approver'),
        ('/deployments/prepare',{'approval_id':approval['id'],'runner_id':runner['id']},'operator')):
        result=client.post(path,headers=idem(tokens[role]),**({'json':body} if body is not None else {}))
        assert result.status_code==409 and result.json()['detail']['code']=='PIN_CHANGE_REQUIRED',result.text
    assert client.post(f"/runner/jobs/{job['id']}/commit",headers=rh).status_code==409
    cancelled=client.get(f"/deployments/{job['id']}",headers=tokens['operator']).json()
    assert cancelled['status']=='CANCELLED' and cancelled['detail']=='PIN_CHANGE_REQUIRED'
    historical=client.get(f"/approvals/{approval['id']}",headers=tokens['auditor']).json()
    assert historical['status']=='REVOKED'
    wire.verify(bytes.fromhex(card['public_key_hex']),bytes.fromhex(historical['signature_hex']),bytes.fromhex(historical['signing_input_hex']))


def test_signed_pin_generation_cannot_be_forged_or_replayed_to_extend_age(api):
    client,app,_,tokens=api
    card,key,_,_=enroll(api)
    endpoint=f"/cards/{card['id']}/pin-state-challenges"
    def sign_state(generation):
        challenge=client.post(endpoint,headers=tokens['approver']).json()
        message=wire.PIN_STATE_PROOF_DOMAIN+bytes.fromhex(challenge['ticket_hex'])+generation.to_bytes(4,'big')
        body={'generation':generation,'signature_hex':key.sign(message,ec.ECDSA(hashes.SHA256())).hex()}
        return challenge,body
    pending,body=sign_state(1)
    complete=endpoint+f"/{pending['id']}/complete"
    assert client.post(complete,headers=tokens['approver'],json=body|{'generation':2}).status_code==400
    assert client.post(complete,headers=tokens['developer'],json=body).status_code==403
    accepted=client.post(complete,headers=tokens['approver'],json=body).json()
    assert accepted['pin_generation']==1
    assert client.post(complete,headers=tokens['approver'],json=body).json()['pin_expires_at']==accepted['pin_expires_at']
    with app.state.store.connect(write=True) as db:
        db.execute('UPDATE cards SET pin_expires_at=? WHERE id=?',(now(),card['id']))
    same,unchanged=sign_state(1)
    rejected=client.post(endpoint+f"/{same['id']}/complete",headers=tokens['approver'],json=unchanged).json()
    assert rejected['pin_change_required']
    old,rollback=sign_state(0)
    assert client.post(endpoint+f"/{old['id']}/complete",headers=tokens['approver'],json=rollback).json()['detail']['code']=='PIN_STATE_ROLLBACK'


@pytest.mark.parametrize('native',[False,True])
def test_due_pin_change_through_bridge_with_loss_recovery_and_native_storage(tmp_path,native):
    if native and not (ROOT/'data/oracle/configured.json').exists():
        pytest.skip('Oracle unavailable')
    bootstrap(tmp_path)
    shutil.copyfile(ROOT/'data/backend-key.pem',tmp_path/'backend-key.pem')
    backend=create_app(tmp_path)
    credentials=json.loads((tmp_path/'demo-credentials.json').read_text())
    runtime=OracleRuntime(tmp_path/'native-card',free_port()) if native else None
    if runtime:runtime.start(create=True)
    transport=NativeTransport(runtime) if native else AppletHarness(auto_authorize=False)
    try:
        with TestClient(backend) as api:
            tokens={}
            for name in ('admin','approver','developer'):
                login=api.post('/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']})
                tokens[name]={'Authorization':'Bearer '+login.json()['access_token']}
            _,draft=prepare_project((api,backend,credentials,tokens))
            bridge=create_bridge(tmp_path,transport=transport,backend_client=api)
            pairing={'X-Bridge-Token':(tmp_path/'bridge-token.txt').read_text()}
            admin,owner=tokens['admin']|pairing,tokens['approver']|pairing
            with TestClient(bridge) as local:
                reader={'reader':transport.readers()[0]}
                assert local.post('/connect',headers=admin,json=reader).status_code==200
                ticket=local.post('/enrollments/prepare',headers=admin,json={'user_id':credentials['accounts']['approver']['id'],'pin_validity_days':30}).json()
                issued=local.post('/enrollments/personalize',headers=admin,json={'enrollment_id':ticket['id'],'pin':'123456','profile':PROFILE}).json()
                assert issued['pin_validity_days']==30
                assert local.post('/connect',headers=owner,json=reader).status_code==200
                assert local.post('/verify-pin',headers=owner,json={'pin':'123456'}).json()['verified']
                request=api.post('/release-requests',headers=idem(tokens['developer']),json=draft).json()
                api.post(f"/release-requests/{request['id']}/submit",headers=idem(tokens['developer']),json={'revision':1})
                pending=api.post(f"/release-requests/{request['id']}/signing-challenges",headers=idem(tokens['approver']),json={'revision':1,'card_id':issued['id']}).json()
                signed=local.post('/decisions/sign',headers=owner,json={'challenge_id':pending['id'],'pin':'123456'})
                assert signed.status_code==200,signed.text
                receipts=local.get('/receipts',headers=owner).json()
                with backend.state.store.connect(write=True) as db:
                    db.execute('UPDATE cards SET pin_expires_at=? WHERE id=?',(now(),issued['id']))
                due=local.post('/verify-pin',headers=owner,json={'pin':'123456'})
                assert due.status_code==200,due.text
                assert due.json()['pin_change_required'] and not due.json()['verified']
                assert local.get('/profile',headers=owner).status_code==401
                same=local.post('/change-pin',headers=owner,json={'old_pin':'123456','new_pin':'123456'})
                assert same.status_code==400 and same.json()['detail']['code']=='PIN_REUSED',same.text
                assert local.post('/connect',headers=owner,json=reader).status_code==200
                original=api.request
                def completion_lost(method,path,**kwargs):
                    if str(path).endswith('/complete') and '/pin-state-challenges/' in str(path) and kwargs.get('json',{}).get('generation')==1:
                        return httpx.Response(503,json={'detail':{'code':'TEST_RESPONSE_LOST'}})
                    return original(method,path,**kwargs)
                with patch.object(api,'request',side_effect=completion_lost):
                    changed=local.post('/change-pin',headers=owner,json={'old_pin':'123456','new_pin':'654321'})
                assert changed.status_code==503 and changed.json()['detail']['pin_changed'],changed.text
                if runtime:
                    runtime.stop()
                    runtime.start()
                assert local.post('/connect',headers=owner,json=reader).status_code==200
                recovered=local.post('/verify-pin',headers=owner,json={'pin':'654321'})
                assert recovered.status_code==200 and recovered.json()['verified'],recovered.text
                registry=api.get(f"/cards/{issued['id']}",headers=tokens['approver']).json()
                assert registry['pin_generation']==1 and not registry['pin_change_required']
                assert registry['pin_expires_at']==registry['pin_changed_at']+30*86400
                assert registry['public_key_hex']==issued['public_key_hex']
                assert local.get('/profile',headers=owner).json()['profile']==PROFILE
                assert local.get('/receipts',headers=owner).json()==receipts
                assert local.post('/change-pin',headers=owner,json={'old_pin':'654321','new_pin':'123456'}).json()['detail']['code']=='PIN_REUSED'
    finally:
        if runtime:
            transport.disconnect()
            runtime.stop()
        else:transport.close()
