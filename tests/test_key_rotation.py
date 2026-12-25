"""On-card automatic rollover, crash recovery, and preservation of encrypted data."""
import concurrent.futures
import json
import shutil
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from releasepass import protocol as wire
from releasepass.backend import create_app
from releasepass.bootstrap import bootstrap
from releasepass.bridge import create_bridge
from releasepass.oracle_runtime import OracleRuntime
from releasepass.pcsc import CardError, checked
from releasepass.store import now
from scripts.build_card import build
from .card_harness import AppletHarness, ROOT
from .test_key_lifetime import deadline
from .test_oracle_phase34 import free_port, select
from .test_phase34 import PROFILE, provision, descriptor, send_sign, read_profile
from .test_releases import prepare_project, idem
from .test_releases import prepared


def test_rotation_policy_shortens_but_cannot_extend_or_revive_existing_key(prepared):
    (api, backend, _, tokens), _, _, card, _ = prepared
    url=f"/cards/{card['id']}/rotation-policy"
    assert api.post(url,headers=tokens['approver'],json={'key_validity_days':1}).status_code==403
    shortened=api.post(url,headers=tokens['admin'],json={'key_validity_days':1})
    assert shortened.status_code==200
    value=shortened.json()
    assert value['key_expires_at']==card['issued_at']+86400
    extended=api.post(url,headers=tokens['admin'],json={'key_validity_days':365}).json()
    assert extended['key_expires_at']==value['key_expires_at']
    deadline(backend,card['id'],now())
    expired=api.post(url,headers=tokens['admin'],json={'key_validity_days':365}).json()
    assert expired['key_status']=='EXPIRED'


def test_rotation_proofs_require_old_and_new_keys_and_complete_once(prepared):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    (api, backend, _, tokens), _, _, card, old_key = prepared
    deadline(backend,card['id'],now())
    endpoint=f"/cards/{card['id']}/key-rotations"
    assert api.post(endpoint,headers=tokens['admin']).status_code==403
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:api.post(endpoint,headers=tokens['approver']),range(2)))
    assert all(result.status_code==200 for result in results)
    first=results[0].json()
    assert first['id']==results[1].json()['id']
    key=ec.generate_private_key(ec.SECP256R1())
    point=wire.public_point(key.public_key())
    ticket=bytes.fromhex(first['ticket_hex'])
    body={'ticket_hex':ticket.hex(),'public_key_hex':point.hex(),
          'old_signature_hex':old_key.sign(wire.ROTATE_OLD_DOMAIN+ticket+point,ec.ECDSA(hashes.SHA256())).hex(),
          'new_signature_hex':key.sign(wire.ROTATE_NEW_DOMAIN+ticket+point,ec.ECDSA(hashes.SHA256())).hex()}
    complete=endpoint+f"/{first['id']}/complete"
    for field in ('old_signature_hex','new_signature_hex'):
        invalid=api.post(complete,headers=tokens['approver'],json=body|{field:'00'*70})
        assert invalid.status_code==400
    assert api.post(complete,headers=tokens['developer'],json=body).status_code==403
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        completed=list(pool.map(lambda _:api.post(complete,headers=tokens['approver'],json=body),range(2)))
    assert all(result.status_code==200 for result in completed)
    renewed=completed[0].json()['card']
    assert renewed['id']==card['id'] and renewed['key_version']==card['key_version']+1
    assert renewed['public_key_hex']==point.hex()
    assert not api.post(endpoint,headers=tokens['approver']).json()['rotation_required']
    with backend.state.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM audit WHERE action='CARD_KEY_ROTATED'").fetchone()[0]==1


def test_revoking_card_while_rotation_pending_rejects_new_authority(prepared):
    (api, backend, _, tokens), _, _, card, _ = prepared
    deadline(backend,card['id'],now())
    endpoint=f"/cards/{card['id']}/key-rotations"
    assert api.post(endpoint,headers=tokens['approver']).status_code==200
    assert api.post(f"/cards/{card['id']}/revoke",headers=tokens['admin'],json={'reason':'Lost during rotation'}).status_code==200
    denied=api.post(endpoint,headers=tokens['approver'])
    assert denied.status_code==409 and denied.json()['detail']['code']=='CARD_REVOKED'


class NativeTransport:
    def __init__(self, runtime):
        self.runtime, self.client = runtime, None
        self.lose_rotation_response = False

    def readers(self): return ['ISOLATED NATIVE ORACLE']
    def connect(self, reader): self.client = self.runtime.client()
    def transmit(self, command):
        result = self.client.transmit(command)
        if command[1] == 0x71 and self.lose_rotation_response:
            self.lose_rotation_response = False
            raise CardError('CARD_REMOVED')
        return result
    def disconnect(self):
        if self.client:
            self.client.close()
            self.client = None


@pytest.mark.skip(reason='Giao thức cũ: APDU cấp thẻ/xoay khóa phase 34 không còn trong applet hiện tại')
@pytest.mark.skipif(not (ROOT / 'data/oracle/configured.json').exists(), reason='Oracle unavailable')
def test_native_automatic_rotation_recovers_lost_response_after_restart(tmp_path):
    bootstrap(tmp_path)
    shutil.copyfile(ROOT/'data/backend-key.pem', tmp_path/'backend-key.pem')
    backend = create_app(tmp_path)
    credentials = json.loads((tmp_path/'demo-credentials.json').read_text())
    runtime = OracleRuntime(tmp_path/'native-card', free_port())
    transport = NativeTransport(runtime)
    try:
        runtime.start(create=True)
        with TestClient(backend) as api:
            tokens = {}
            for name in ('admin','approver','developer','auditor'):
                login = api.post('/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']})
                tokens[name] = {'Authorization':'Bearer '+login.json()['access_token']}
            _, draft = prepare_project((api,backend,credentials,tokens))
            bridge = create_bridge(tmp_path,transport=transport,backend_client=api)
            with TestClient(bridge) as local:
                pairing = {'X-Bridge-Token':(tmp_path/'bridge-token.txt').read_text()}
                admin, owner = tokens['admin']|pairing, tokens['approver']|pairing
                reader = {'reader':transport.readers()[0]}
                assert local.post('/connect',headers=admin,json=reader).status_code == 200
                ticket = local.post('/enrollments/prepare',headers=admin,json={'user_id':credentials['accounts']['approver']['id'],'key_validity_days':1}).json()
                response = local.post('/enrollments/personalize',headers=admin,json={'enrollment_id':ticket['id'],'pin':'123456','profile':PROFILE})
                assert response.status_code == 200,response.text
                card = response.json()
                assert local.post('/connect',headers=owner,json=reader).status_code == 200
                created = api.post('/release-requests',headers=idem(tokens['developer']),json=draft).json()
                api.post(f"/release-requests/{created['id']}/submit",headers=idem(tokens['developer']),json={'revision':1})
                challenge = api.post(f"/release-requests/{created['id']}/signing-challenges",headers=idem(tokens['approver']),json={'revision':1,'card_id':card['id']}).json()
                signed = local.post('/decisions/sign',headers=owner,json={'challenge_id':challenge['id'],'pin':'123456'})
                assert signed.status_code == 200,signed.text
                receipt = local.get('/receipts/0',headers=owner).json()
                storage = local.get('/storage',headers=owner).json()
                deadline(backend,card['id'],now())
                transport.lose_rotation_response = True
                lost = local.post('/verify-pin',headers=owner,json={'pin':'123456'})
                assert lost.status_code == 400 and lost.json()['detail']['code'] == 'CARD_REMOVED'
                runtime.stop()
                runtime.start()
                assert local.post('/connect',headers=owner,json=reader).status_code == 200
                recovered = local.post('/verify-pin',headers=owner,json={'pin':'123456'})
                assert recovered.status_code == 200,recovered.text
                assert recovered.json()['key_rotated'] and recovered.json()['key_version'] == 2
                renewed = api.get(f"/cards/{card['id']}",headers=tokens['approver']).json()
                assert renewed['key_status'] == 'EXPIRING' and renewed['public_key_hex'] != card['public_key_hex']
                assert renewed['key_validity_days'] == 1
                assert local.get('/profile',headers=owner).json()['profile'] == PROFILE
                assert local.get('/receipts/0',headers=owner).json() == receipt
                after = local.get('/storage',headers=owner).json()
                assert after['salt_hex'] == storage['salt_hex'] and after['sign_counter'] == storage['sign_counter']
                historical = api.get(f"/cards/{card['id']}/keys",headers=tokens['approver']).json()
                assert len(historical) == 2 and historical[0]['public_key_hex'] == card['public_key_hex']
                wire.verify(bytes.fromhex(historical[0]['public_key_hex']),bytes.fromhex(receipt['signature_hex']),wire.signing_input(bytes.fromhex(receipt['descriptor_hex']),int(receipt['sign_counter'])))
                # A separate request now signs with v2 while keeping the same card/profile/counter.
                created2 = api.post('/release-requests',headers=idem(tokens['developer']),json=draft).json()
                api.post(f"/release-requests/{created2['id']}/submit",headers=idem(tokens['developer']),json={'revision':1})
                challenge2 = api.post(f"/release-requests/{created2['id']}/signing-challenges",headers=idem(tokens['approver']),json={'revision':1,'card_id':card['id']}).json()
                result2 = local.post('/decisions/sign',headers=owner,json={'challenge_id':challenge2['id'],'pin':'123456'})
                assert result2.status_code == 200,result2.text
                assert result2.json()['approval']['key_version'] == 2
                assert local.get('/receipts',headers=owner).json()['total'] == 2
                with backend.state.store.connect() as db:
                    assert db.execute("SELECT COUNT(*) FROM audit WHERE action='CARD_KEY_ROTATED'").fetchone()[0] == 1
    finally:
        transport.disconnect()
        runtime.stop()


@pytest.mark.parametrize('stage,new_active',[('ROTATION_BEFORE_COMMIT',False),('ROTATION_AFTER_COMMIT',True)])
@pytest.mark.skipif(not (ROOT / 'data/oracle/configured.json').exists(), reason='Oracle unavailable')
def test_native_key_switch_power_cut_is_atomic(tmp_path,stage,new_active):
    import secrets
    import uuid
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    sources = tmp_path/'src'
    shutil.copytree(ROOT/'card/legacy-v2/src',sources)
    source = sources/'releasepass/card/ReleasePassApplet.java'
    original = source.read_text(encoding='utf-8')
    source.write_text(original.replace('// '+stage,'// '+stage+'\n        while(scratch[2303]==0) {}'),encoding='utf-8')
    cap = build(output_dir=tmp_path/'build',source_dir=sources)
    runtime = OracleRuntime(tmp_path/'card',free_port(),cap_path=cap)
    client = None
    try:
        runtime.start(create=True)
        with runtime.client() as initial:
            select(initial)
            info, point, backend_key = provision(initial)
            checked(initial.transmit(wire.command(0x20,b'123456')))
            saved = send_sign(initial,descriptor(info),backend_key)
        ticket = wire.rotation_ticket(str(uuid.uuid4()),info['card_id'],info['user_id'],info['key_version'],info['key_version']+1,point,secrets.token_bytes(32))
        signature = backend_key.sign(ticket,ec.ECDSA(hashes.SHA256()))
        client = runtime.client()
        select(client)
        checked(client.transmit(wire.command(0x20,b'123456')))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            operation = executor.submit(client.transmit,wire.command(0x71,wire.envelope(ticket,signature),extended=True))
            time.sleep(3)
            assert not operation.done()
            runtime._terminate_owned()
            with pytest.raises(RuntimeError): operation.result(timeout=25)
        try: client.close()
        except RuntimeError: pass
        client = None
        runtime.stop()
        runtime.start()
        with runtime.client() as restored:
            select(restored)
            checked(restored.transmit(wire.command(0x20,b'123456')))
            assert read_profile(restored) == PROFILE
            assert checked(restored.transmit(wire.command(0x42,b'\0\0',extended=True))) == saved
            current = wire.decode_info(checked(restored.transmit(wire.command(0x10))))
            assert current['key_version'] == info['key_version'] + int(new_active)
            public = checked(restored.transmit(wire.command(0x11)))
            assert (public != point) == new_active
            if new_active:
                proof = wire.decode_rotation_proof(checked(restored.transmit(wire.command(0x72,extended=True))))
                wire.verify(point,bytes.fromhex(proof['old_signature_hex']),wire.ROTATE_OLD_DOMAIN+ticket+public)
                wire.verify(public,bytes.fromhex(proof['new_signature_hex']),wire.ROTATE_NEW_DOMAIN+ticket+public)
    finally:
        if client:
            try: client.close()
            except (RuntimeError,OSError): pass
        runtime.stop()
