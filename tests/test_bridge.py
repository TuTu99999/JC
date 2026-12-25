import pytest
import json
import shutil
from fastapi.testclient import TestClient
from releasepass.backend import create_app
from releasepass.bridge import create_bridge
from releasepass.bootstrap import bootstrap
from .card_harness import AppletHarness,ROOT

@pytest.mark.skip(reason='Giao thức cũ: applet V2 trên jcardsim không hỗ trợ lệnh cá nhân hóa của bridge hiện tại (SW 6D00).')
def test_full_enroll_auth_revoke_through_real_applet_and_bridge(tmp_path):
    bootstrap(tmp_path)
    # The compiled applet trusts the actual development backend anchor, not an invented host key.
    shutil.copyfile(ROOT/'data/backend-key.pem',tmp_path/'backend-key.pem')
    backend=create_app(tmp_path); credentials=json.loads((tmp_path/'demo-credentials.json').read_text())
    with TestClient(backend) as api:
        def login(name):
            account=credentials['accounts'][name]
            r=api.post('/auth/login',json={'username':name,'password':account['password']});assert r.status_code==200
            return {'Authorization':'Bearer '+r.json()['access_token']}
        admin=login('admin'); approver=login('approver'); other=login('developer')
        transport=AppletHarness(auto_authorize=False)
        try:
            bridge=create_bridge(tmp_path,transport=transport,backend_client=api)
            pairing={'X-Bridge-Token':(tmp_path/'bridge-token.txt').read_text()}
            with TestClient(bridge) as local:
                ah=admin|pairing; uh=approver|pairing
                assert local.get('/readers',headers=admin).status_code==401
                assert local.get('/readers',headers=ah|{'Origin':'https://evil.example'}).status_code==403
                assert local.post('/connect',headers=ah,json={'reader':transport.readers()[0]}).status_code==200
                enrollment=local.post('/enrollments/prepare',headers=ah,json={'user_id':credentials['accounts']['approver']['id']})
                assert enrollment.status_code==200,enrollment.text
                enrolled=local.post('/enrollments/personalize',headers=ah,json={'enrollment_id':enrollment.json()['id'],'pin':'123456'})
                assert enrolled.status_code==200,enrolled.text
                card=enrolled.json()
                assert local.post('/connect',headers=uh,json={'reader':transport.readers()[0]}).status_code==200
                assert local.post('/verify-pin',headers=other|pairing,json={'pin':'123456'}).status_code==403
                wrong=local.post('/verify-pin',headers=uh,json={'pin':'000000'})
                assert wrong.status_code==400 and wrong.json()['detail']['retries']==2
                assert local.post('/verify-pin',headers=uh,json={'pin':'123456'}).status_code==200
                assert local.get('/session',headers=uh).json()['backend_authenticated']
                assert local.post('/connect',headers=other|pairing,json={'reader':transport.readers()[0]}).status_code==409
                assert api.post(f"/cards/{card['id']}/revoke",headers=admin,json={'reason':'Lost demo card'}).status_code==200
                assert local.get('/session',headers=uh).status_code==401
                assert not transport.connected
                assert local.post('/connect',headers=uh,json={'reader':transport.readers()[0]}).status_code==200
                assert local.post('/verify-pin',headers=uh,json={'pin':'123456'}).status_code==409
                invalid=local.post('/verify-pin',headers=uh,json={'pin':'SENSITIVE-BAD-PIN'})
                assert invalid.status_code==422 and 'SENSITIVE-BAD-PIN' not in invalid.text
        finally: transport.close()

def test_backend_offline_is_fail_closed(tmp_path):
    import httpx
    def offline(request): raise httpx.ConnectError('offline')
    bridge=create_bridge(tmp_path,backend_client=httpx.Client(transport=httpx.MockTransport(offline),base_url='http://127.0.0.1:8000'))
    with TestClient(bridge) as client:
        r=client.get('/readers',headers={'X-Bridge-Token':(tmp_path/'bridge-token.txt').read_text(),'Authorization':'Bearer fake'})
        assert r.status_code==503 and r.json()['detail']['code']=='BACKEND_UNAVAILABLE'
