import pytest
import json
import shutil
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from releasepass import protocol as wire
from releasepass.pcsc import checked
from releasepass.backend import create_app
from releasepass.bootstrap import bootstrap
from releasepass.bridge import create_bridge
from .card_harness import AppletHarness, ROOT
from .test_phase34 import PROFILE
from .test_releases import idem, prepare_project


@pytest.mark.skip(reason='Giao thức cũ: applet V2 trên jcardsim không hỗ trợ lệnh cá nhân hóa của bridge hiện tại (SW 6D00).')
def test_profile_pin_rotation_signing_and_response_loss_recovery_through_bridge(tmp_path):
    bootstrap(tmp_path)
    shutil.copyfile(ROOT / 'data/backend-key.pem', tmp_path / 'backend-key.pem')
    backend = create_app(tmp_path)
    credentials = json.loads((tmp_path / 'demo-credentials.json').read_text())
    transport = AppletHarness(auto_authorize=False)
    try:
        with TestClient(backend) as api:
            tokens = {}
            for name in ('admin', 'developer', 'approver'):
                response = api.post('/auth/login', json={'username': name, 'password': credentials['accounts'][name]['password']})
                assert response.status_code == 200
                tokens[name] = {'Authorization': 'Bearer ' + response.json()['access_token']}
            _, draft = prepare_project((api, backend, credentials, tokens))
            bridge = create_bridge(tmp_path, transport=transport, backend_client=api)
            with TestClient(bridge) as local:
                pairing = {'X-Bridge-Token': (tmp_path / 'bridge-token.txt').read_text().strip()}
                admin = tokens['admin'] | pairing
                user = tokens['approver'] | pairing
                reader = {'reader': transport.readers()[0]}
                assert local.post('/connect', headers=admin, json=reader).status_code == 200
                ticket = local.post('/enrollments/prepare', headers=admin,
                                    json={'user_id': credentials['accounts']['approver']['id']}).json()
                enrolled = local.post('/enrollments/personalize', headers=admin,
                                      json={'enrollment_id': ticket['id'], 'pin': '123456', 'profile': PROFILE})
                assert enrolled.status_code == 200, enrolled.text
                card = enrolled.json()
                assert local.post('/connect', headers=user, json=reader).status_code == 200
                assert local.get('/profile', headers=user).status_code == 401
                assert local.post('/verify-pin', headers=user, json={'pin': '123456'}).status_code == 200
                assert local.get('/profile', headers=user).json()['profile'] == PROFILE
                # Owners may update contact email. Identity changes now require
                # an Admin-staged edit with fresh cardholder consent.
                forged = local.post('/profile', headers=user, json={'display_name': 'Trần Bình'})
                assert forged.status_code == 403 and forged.json()['detail']['code'] == 'ADMIN_PROFILE_REQUIRED'
                updated = {'display_name': PROFILE['display_name'], 'email': 'binh@example.test', 'department': PROFILE['department']}
                result = local.post('/profile', headers=user, json=updated)
                assert result.status_code == 200 and not result.json()['synced'], result.text
                assert result.json()['profile']['employee_code'] == PROFILE['employee_code']
                assert local.post('/profile', headers=user, json=updated | {'employee_code': 'ATTACK'}).status_code == 422
                assert local.post('/profile/sync', headers=user).json()['synced']
                assert api.get('/me/profile', headers=tokens['approver']).json()['profile']['display_name'] == updated['display_name']

                def new_challenge():
                    created = api.post('/release-requests', headers=idem(tokens['developer']), json=draft)
                    assert created.status_code == 201, created.text
                    row = created.json()
                    assert api.post(f"/release-requests/{row['id']}/submit", headers=idem(tokens['developer']), json={'revision': 1}).status_code == 200
                    result = api.post(f"/release-requests/{row['id']}/signing-challenges", headers=idem(tokens['approver']), json={'revision': 1, 'card_id': card['id']})
                    assert result.status_code == 201, result.text
                    return result.json()

                challenge = new_challenge()
                body = {'challenge_id': challenge['id'], 'pin': '123456'}
                signed = local.post('/decisions/sign', headers=user, json=body)
                assert signed.status_code == 200, signed.text
                result = signed.json()
                assert result['backend_accepted'] and result['approval']['status'] == 'ISSUED'
                proof = result['receipt']
                wire.verify(bytes.fromhex(card['public_key_hex']), bytes.fromhex(proof['signature_hex']),
                            wire.signing_input(bytes.fromhex(proof['descriptor_hex']), int(proof['sign_counter'])))
                assert local.post('/decisions/sign', headers=user, json=body).json()['approval']['id'] == result['approval']['id']
                second = new_challenge()
                original = api.request
                def response_lost(method, path, **kwargs):
                    response = original(method, path, **kwargs)
                    if str(path) == f"/signing-challenges/{second['id']}/complete":
                        assert response.status_code == 200, response.text
                        return httpx.Response(503, json={'detail': {'code': 'TEST_RESPONSE_LOST'}})
                    return response
                with patch.object(api, 'request', side_effect=response_lost):
                    lost = local.post('/decisions/sign', headers=user, json={'challenge_id': second['id'], 'pin': '123456'})
                assert lost.status_code == 503 and lost.json()['detail']['card_signed'], lost.text
                assert lost.json()['detail']['code'] == 'CARD_SIGNED_BACKEND_REJECTED'
                receipts = local.get('/receipts', headers=user)
                assert receipts.status_code == 200 and receipts.json()['total'] == 2, receipts.text
                recovered = local.post('/decisions/complete', headers=user, json={'receipt_index': 1})
                assert recovered.status_code == 200 and recovered.json()['backend_accepted'], recovered.text
                with backend.state.store.connect() as db:
                    assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0] == 2
                changed = local.post('/change-pin', headers=user, json={'old_pin': '123456', 'new_pin': '654321'})
                assert changed.status_code == 200 and changed.json()['pin_changed'], changed.text
                assert local.get('/session', headers=user).status_code == 403
                assert local.post('/connect', headers=user, json=reader).status_code == 200
                assert local.post('/verify-pin', headers=user, json={'pin': '123456'}).json()['detail']['retries'] == 2
                verified = local.post('/verify-pin', headers=user, json={'pin': '654321'})
                assert verified.status_code == 200, verified.text
                assert local.get('/profile', headers=user).json()['profile']['display_name'] == updated['display_name']
                assert local.get('/receipts', headers=user).json()['receipts'] == receipts.json()['receipts']
                # Fill the remaining slots using an explicit test authority. The
                # shipped bridge itself must archive the full batch before #33.
                from .card_harness import authorize_transport
                from .test_phase34 import descriptor, send_sign
                from cryptography.hazmat.primitives import serialization
                authority=serialization.load_pem_private_key((ROOT/'data/backend-key.pem').read_bytes(),None)
                card_info=wire.decode_info(checked(transport.transmit(wire.command(0x10))))
                authorize_transport(transport)
                try:
                    for _ in range(30):
                        transport.transmit(wire.command(0x20,b'654321'))
                        send_sign(transport,descriptor(card_info),authority)
                finally:
                    transport.transmit=transport.raw_transmit
                    del transport.raw_transmit
                third=new_challenge()
                continued=local.post('/decisions/sign',headers=user,json={'challenge_id':third['id'],'pin':'654321'})
                assert continued.status_code==200,continued.text
                assert continued.json()['receipt']['sign_counter']=='33'
                assert local.get('/storage',headers=user).json()['receipt_count']==1
                history=api.get('/me/receipt-archives',headers=tokens['approver'])
                assert history.status_code==200 and history.json()['total']==32,history.text
                assert api.post(f"/cards/{card['id']}/revoke", headers=tokens['admin'], json={'reason': 'Lost fixture'}).status_code == 200
                assert local.get('/profile', headers=user).status_code == 401
                assert not transport.connected
    finally:
        transport.close()
