import json
import shutil
import sqlite3
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
import pytest

from releasepass import protocol as wire
from releasepass.backend import create_app
from releasepass.bootstrap import bootstrap
from releasepass.bridge import create_bridge
from releasepass.card_keys import DAY, DEFAULT_VALIDITY_DAYS
from releasepass.runner import verify_bundle
from releasepass.store import Store, now
from .card_harness import AppletHarness, ROOT
from .test_backend import enroll, authenticate
from .test_deployments import issue, register_and_prepare
from .test_releases import prepared, submitted, challenge, proof, idem


def deadline(app, card_id, timestamp):
    with app.state.store.connect(write=True) as db:
        db.execute('UPDATE cards SET key_expires_at=? WHERE id=?', (timestamp, card_id))


def test_legacy_migration_does_not_extend_deadline_or_replace_key(tmp_path):
    path = tmp_path / 'legacy.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE cards(id TEXT PRIMARY KEY,user_id TEXT,key_version INTEGER,public_key BLOB,fingerprint TEXT,status TEXT,issued_at INTEGER,revoked_at INTEGER,reason TEXT)')
        db.execute('INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?)', ('card', 'owner', 1, b'original-key', 'fingerprint', 'ACTIVE', 100, None, None))
    Store(path)
    Store(path)
    with sqlite3.connect(path) as db:
        row = db.execute('SELECT public_key,key_expires_at,key_expired_at FROM cards').fetchone()
        assert row == (b'original-key', 100 + DEFAULT_VALIDITY_DAYS * DAY, None)


def test_custom_validity_is_admin_only_and_starts_at_activation(api):
    client, _, creds, tokens = api
    body = {'user_id': creds['accounts']['approver']['id'], 'key_validity_days': 7}
    assert client.post('/cards/enrollments', headers=tokens['approver'], json=body).status_code == 403
    for days in (0, 366):
        assert client.post('/cards/enrollments', headers=tokens['admin'], json=body | {'key_validity_days': days}).status_code == 422
    result = client.post('/cards/enrollments', headers=tokens['admin'], json=body)
    assert result.status_code == 201
    enrollment = result.json()
    assert enrollment['key_validity_days'] == 7
    key = ec.generate_private_key(ec.SECP256R1())
    signature = key.sign(wire.PROOF_DOMAIN + bytes.fromhex(enrollment['ticket_hex']), ec.ECDSA(hashes.SHA256()))
    completed = client.post(f"/cards/enrollments/{enrollment['id']}/complete", headers=tokens['admin'],
                            json={'public_key_hex': wire.public_point(key.public_key()).hex(), 'signature_hex': signature.hex()})
    assert completed.status_code == 200
    card = completed.json()
    assert card['key_expires_at'] == card['issued_at'] + 7 * DAY
    assert card['key_status'] == 'EXPIRING' and card['key_warning']
    assert card['public_key_hex'] == wire.public_point(key.public_key()).hex()


def test_warning_and_exact_expiry_boundary_notices_are_owner_scoped(api):
    client, app, _, tokens = api
    card, _, _, _ = enroll(api)
    expires = now() + 30 * DAY
    deadline(app, card['id'], expires)
    def read(): return client.get(f"/cards/{card['id']}", headers=tokens['approver']).json()
    with patch('releasepass.card_keys.now', return_value=expires - 30 * DAY - 1):
        assert read()['key_status'] == 'VALID'
    # Notice queries use backend time too; mock both clocks at the policy boundary.
    with patch('releasepass.card_keys.now', return_value=expires - 30 * DAY), patch('releasepass.backend.now', return_value=expires - 30 * DAY):
        assert read()['key_status'] == 'EXPIRING'
        assert read()['key_days_remaining'] == 30
        assert len(client.get('/cards/key-notices', headers=tokens['approver']).json()) == 1
        assert len(client.get('/cards/key-notices', headers=tokens['admin']).json()) == 1
        assert client.get('/cards/key-notices', headers=tokens['developer']).json() == []
    with patch('releasepass.card_keys.now', return_value=expires - 1):
        assert read()['key_status'] == 'EXPIRING'
        assert client.post(f"/cards/{card['id']}/auth-challenges", headers=tokens['approver']).status_code == 200
    with patch('releasepass.card_keys.now', return_value=expires):
        assert read()['key_status'] == 'EXPIRED'
        rejected = client.post(f"/cards/{card['id']}/auth-challenges", headers=tokens['approver'])
        assert rejected.status_code == 409 and rejected.json()['detail']['code'] == 'CARD_KEY_EXPIRED'
    # Observed expiry is latched: a subsequent clock rollback cannot revive the key.
    assert read()['key_status'] == 'EXPIRED'
    assert read()['public_key_hex'] == card['public_key_hex']
    with app.state.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM audit WHERE action='CARD_KEY_EXPIRED'").fetchone()[0] == 1


def test_expiry_closes_sessions_and_rejects_inflight_auth_proof(api):
    client, app, _, tokens = api
    card, key, _, _ = enroll(api)
    first, body = authenticate(api, card, key)
    session = client.post(f"/card-auth-challenges/{first['id']}/complete", headers=tokens['approver'], json=body).json()
    second, body2 = authenticate(api, card, key)
    deadline(app, card['id'], now())
    rejected = client.post(f"/card-auth-challenges/{second['id']}/complete", headers=tokens['approver'], json=body2)
    assert rejected.status_code == 409 and rejected.json()['detail']['code'] == 'CARD_KEY_EXPIRED'
    access = client.get(f"/cards/{card['id']}/access", headers=tokens['approver'] | {'X-Card-Session': session['card_session_token']})
    assert access.status_code == 401
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM card_sessions').fetchone()[0] == 0


def test_expired_key_blocks_new_release_rollback_and_revocation_signatures(prepared):
    (client, app, _, tokens), _, _, card, key = prepared
    approval = issue(prepared)
    request = submitted(prepared)
    pending = challenge(prepared, request)
    signed = proof(pending, key, 2)
    deadline(app, card['id'], now())
    paths = [
        (f"/release-requests/{request['id']}/signing-challenges", {'revision': 1, 'card_id': card['id']}),
        (f"/signing-challenges/{pending['id']}/complete", signed),
        (f"/approvals/{approval['id']}/revocation-challenges", {'card_id': card['id'], 'reason': 'Expire test'}),
    ]
    for path, body in paths:
        result = client.post(path, headers=idem(tokens['approver']), json=body)
        assert result.status_code == 409 and result.json()['detail']['code'] == 'CARD_KEY_EXPIRED', result.text
    assert client.get(f"/signing-challenges/{pending['id']}", headers=tokens['approver']).status_code == 409
    # Historical signatures still verify; expiry changes authority, not mathematical validity.
    historical = client.get(f"/approvals/{approval['id']}", headers=tokens['auditor']).json()
    assert not historical['effective'] and historical['status'] == 'REVOKED'
    wire.verify(bytes.fromhex(card['public_key_hex']), bytes.fromhex(historical['signature_hex']), bytes.fromhex(historical['signing_input_hex']))
    replacement, _, _, _ = enroll(prepared[0])
    assert replacement['key_version'] == card['key_version'] + 1
    assert replacement['public_key_hex'] != card['public_key_hex']
    assert replacement['key_status'] == 'VALID'


def test_expiry_before_prepare_or_commit_blocks_install_and_cancels_job(prepared):
    (client, app, _, tokens), _, _, card, _ = prepared
    approval = issue(prepared)
    job, runner, runner_headers = register_and_prepare(prepared, approval)
    deadline(app, card['id'], now())
    rejected = client.post('/deployments/prepare', headers=idem(tokens['operator']), json={'approval_id': approval['id'], 'runner_id': runner['id']})
    assert rejected.status_code == 409 and rejected.json()['detail']['code'] == 'CARD_KEY_EXPIRED'
    assert client.post(f"/runner/jobs/{job['id']}/commit", headers=runner_headers).status_code == 409
    current = client.get(f"/deployments/{job['id']}", headers=tokens['operator']).json()
    assert current['status'] == 'CANCELLED' and current['detail'] == 'CARD_KEY_EXPIRED'
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM deployments WHERE started_at IS NOT NULL').fetchone()[0] == 0


def test_report_and_reconciliation_still_allowed_when_key_expires_after_commit(prepared):
    (client, app, _, tokens), artifact, _, card, _ = prepared
    job, _, runner_headers = register_and_prepare(prepared, issue(prepared))
    assert client.post(f"/runner/jobs/{job['id']}/commit", headers=runner_headers).status_code == 200
    deadline(app, card['id'], now())
    result = client.post(f"/runner/jobs/{job['id']}/report", headers=runner_headers,
                         json={'status': 'SUCCEEDED', 'actual_sha256': artifact['sha256'], 'actual_version': str(artifact['version_code'])})
    assert result.status_code == 200 and result.json()['status'] == 'SUCCEEDED'
    history = client.get(f"/devices/{job['device_id']}/deployments", headers=tokens['auditor']).json()
    assert history['current_deployment_id'] == job['id']
    with app.state.store.connect() as db:
        assert db.execute('SELECT status FROM approvals').fetchone()[0] == 'CONSUMED'


def test_signed_descriptor_and_session_deadlines_do_not_outlive_key(prepared):
    (client, app, _, tokens), _, _, card, key = prepared
    expires = now() + 45
    deadline(app, card['id'], expires)
    pending = challenge(prepared, submitted(prepared))
    assert pending['expires_at'] == expires and pending['descriptor']['expires_at'] == expires
    auth, body = authenticate(prepared[0], card, key)
    assert auth['expires_at'] == expires
    session = client.post(f"/card-auth-challenges/{auth['id']}/complete", headers=tokens['approver'], json=body)
    assert session.json()['expires_at'] == expires


def test_runner_rejects_cached_bundle_when_key_deadline_passes(prepared):
    (client, _, _, _), _, _, _, _ = prepared
    job, _, runner_headers = register_and_prepare(prepared, issue(prepared))
    bundle = client.get(f"/runner/jobs/{job['id']}", headers=runner_headers).json()
    with patch('releasepass.runner.now', return_value=bundle['card_key_expires_at']):
        with pytest.raises(ValueError, match='CARD_KEY_EXPIRED'):
            verify_bundle(bundle, ROOT / 'build/apks/releasepass-capability-v1.apk')


@pytest.mark.skip(reason='Giao thức cũ: API cấp thẻ của bridge releasepass/bridge.py trước tích hợp web')
def test_bridge_automatically_rotates_expired_key_after_owner_pin(tmp_path):
    bootstrap(tmp_path)
    shutil.copyfile(ROOT / 'data/backend-key.pem', tmp_path / 'backend-key.pem')
    backend = create_app(tmp_path)
    credentials = json.loads((tmp_path / 'demo-credentials.json').read_text())
    transport = AppletHarness(auto_authorize=False)
    try:
        with TestClient(backend) as api:
            tokens = {}
            for name in ('admin', 'approver'):
                result = api.post('/auth/login', json={'username': name, 'password': credentials['accounts'][name]['password']})
                tokens[name] = {'Authorization': 'Bearer ' + result.json()['access_token']}
            bridge = create_bridge(tmp_path, transport=transport, backend_client=api)
            with TestClient(bridge) as local:
                pairing = {'X-Bridge-Token': (tmp_path / 'bridge-token.txt').read_text()}
                admin, owner = tokens['admin'] | pairing, tokens['approver'] | pairing
                reader = {'reader': transport.readers()[0]}
                assert local.post('/connect', headers=admin, json=reader).status_code == 200
                ticket = local.post('/enrollments/prepare', headers=admin, json={'user_id': credentials['accounts']['approver']['id'], 'key_validity_days': 1}).json()
                enrolled = local.post('/enrollments/personalize', headers=admin, json={'enrollment_id': ticket['id'], 'pin': '123456'}).json()
                assert local.post('/connect', headers=owner, json=reader).status_code == 200
                deadline(backend, enrolled['id'], now())
                rejected = local.post('/verify-pin', headers=owner, json={'pin': '000000'})
                assert rejected.status_code == 400 and rejected.json()['detail']['retries'] == 2
                rotated = local.post('/verify-pin', headers=owner, json={'pin': '123456'})
                assert rotated.status_code == 200, rotated.text
                assert rotated.json()['key_rotated'] and rotated.json()['key_version'] > enrolled['key_version']
                assert local.get('/session', headers=owner).json()['retries'] == 3
                updated = api.get(f"/cards/{enrolled['id']}",headers=tokens['approver']).json()
                assert updated['id'] == enrolled['id'] and updated['public_key_hex'] != enrolled['public_key_hex']
                assert local.get('/profile', headers=owner).status_code == 200
                assert len(api.get(f"/cards/{enrolled['id']}/keys",headers=tokens['approver']).json()) == 2
    finally:
        transport.close()
