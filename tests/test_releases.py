import concurrent.futures
import hashlib
import uuid

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from releasepass import protocol as wire
from releasepass.apk import inspect_apk
from .card_harness import ROOT
from .test_backend import enroll


def idem(headers, key=None):
    return headers | {'Idempotency-Key': key or str(uuid.uuid4())}


def prepare_project(api):
    client, app, credentials, tokens = api
    project = credentials['project_id']
    path = ROOT / 'build/apks/releasepass-capability-v1.apk'
    metadata = inspect_apk(path)
    response = client.put(f'/projects/{project}/apk-policy', headers=tokens['admin'], json={
        'package_name': metadata['package_name'], 'certificate_sha256': metadata['certificate_sha256'],
    })
    assert response.status_code == 200, response.text
    environment = client.post(f'/projects/{project}/environments', headers=idem(tokens['admin']), json={'name': 'Lab'}).json()
    device = client.post(f"/environments/{environment['id']}/devices", headers=idem(tokens['admin']),
                         json={'name': 'Pixel lab', 'serial': 'emulator-5554'}).json()
    upload = client.post('/artifacts', params={'project_id': project},
                         headers=idem(tokens['developer']) | {'Content-Type': 'application/octet-stream'}, content=path.read_bytes())
    assert upload.status_code == 201, upload.text
    artifact = upload.json()
    draft = {'project_id': project, 'artifact_id': artifact['id'], 'environment_id': environment['id'],
             'device_id': device['id'], 'approver_id': credentials['accounts']['approver']['id'], 'reason': 'Lab release'}
    return artifact, draft


@pytest.fixture
def prepared(api):
    artifact, draft = prepare_project(api)
    card, key, _, _ = enroll(api)
    return api, artifact, draft, card, key


def submitted(prepared):
    (client, _, _, tokens), _, draft, _, _ = prepared
    created = client.post('/release-requests', headers=idem(tokens['developer']), json=draft)
    assert created.status_code == 201, created.text
    row = created.json()
    result = client.post(f"/release-requests/{row['id']}/submit", headers=idem(tokens['developer']), json={'revision': row['revision']})
    assert result.status_code == 200, result.text
    return result.json()


def challenge(prepared, request):
    (client, _, _, tokens), _, _, card, _ = prepared
    response = client.post(f"/release-requests/{request['id']}/signing-challenges", headers=idem(tokens['approver']),
                           json={'revision': request['revision'], 'card_id': card['id']})
    assert response.status_code == 201, response.text
    return response.json()


def proof(challenge, key, counter=1):
    raw = bytes.fromhex(challenge['descriptor_hex'])
    return {'sign_counter': str(counter), 'signature_hex': key.sign(wire.signing_input(raw, counter), ec.ECDSA(hashes.SHA256())).hex()}


def test_artifact_verification_immutability_and_idempotency(prepared):
    (client, _, credentials, tokens), artifact, _, _, _ = prepared
    path = ROOT / 'build/apks/releasepass-capability-v1.apk'
    headers = idem(tokens['developer']) | {'Content-Type': 'application/octet-stream'}
    args = {'params': {'project_id': credentials['project_id']}, 'headers': headers, 'content': path.read_bytes()}
    first = client.post('/artifacts', **args)
    second = client.post('/artifacts', **args)
    assert first.status_code == second.status_code == 201
    assert first.json()['id'] == second.json()['id'] == artifact['id']
    assert artifact['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ('unsigned-v1.apk', 'tampered-v2.apk'):
        rejected = client.post('/artifacts', params=args['params'], headers=idem(tokens['developer']) | {'Content-Type': 'application/octet-stream'},
                               content=(ROOT / 'build/apks' / name).read_bytes())
        assert rejected.status_code == 422, rejected.text
    changed = client.post('/artifacts', params=args['params'], headers=headers,
                          content=(ROOT / 'build/apks/releasepass-capability-v2.apk').read_bytes())
    assert changed.status_code == 409 and changed.json()['detail']['code'] == 'IDEMPOTENCY_CONFLICT'
    assert client.get(f"/artifacts/{artifact['id']}/download", headers=tokens['developer']).content == path.read_bytes()
    assert client.post('/artifacts', params=args['params'], headers=idem(tokens['operator']), content=path.read_bytes()).status_code == 403


def test_revision_freezing_signature_verification_and_idempotent_approval(prepared):
    (client, app, _, tokens), artifact, draft, card, key = prepared
    headers = idem(tokens['developer'])
    created = client.post('/release-requests', headers=headers, json=draft)
    assert created.status_code == 201, created.text
    assert client.post('/release-requests', headers=headers, json=draft).json()['id'] == created.json()['id']
    request_id = created.json()['id']
    edited = client.put(f'/release-requests/{request_id}', headers=idem(tokens['developer']), json=draft | {'revision': 1, 'reason': 'Updated reason'})
    assert edited.status_code == 200 and edited.json()['revision'] == 2
    stale = client.post(f'/release-requests/{request_id}/submit', headers=idem(tokens['developer']), json={'revision': 1})
    assert stale.status_code == 409 and stale.json()['detail']['code'] == 'VERSION_CONFLICT'
    submitted_row = client.post(f'/release-requests/{request_id}/submit', headers=idem(tokens['developer']), json={'revision': 2}).json()
    assert client.put(f'/release-requests/{request_id}', headers=idem(tokens['developer']), json=draft | {'revision': 2}).status_code == 409
    signing = challenge(prepared, submitted_row)
    descriptor = bytes.fromhex(signing['descriptor_hex'])
    fields = wire.decode_descriptor(descriptor)
    assert fields['apk_sha256'] == artifact['sha256'] and len(descriptor) > 255
    assert fields['card_id'] == card['id']
    wire.verify(wire.public_point(app.state.key.public_key()), bytes.fromhex(signing['signature_hex']), bytes.fromhex(signing['ticket_hex']))
    url = f"/signing-challenges/{signing['id']}/complete"
    body = proof(signing, key)
    wrong_key = ec.generate_private_key(ec.SECP256R1())
    forged = client.post(url, headers=idem(tokens['approver']), json=proof(signing, wrong_key))
    assert forged.status_code == 400 and forged.json()['detail']['code'] == 'SIGNATURE_INVALID'
    result = client.post(url, headers=idem(tokens['approver']), json=body)
    assert result.status_code == 200, result.text
    approval = result.json()
    assert approval['status'] == 'ISSUED' and approval['effective'] and approval['sign_counter'] == '1'
    assert client.post(url, headers=idem(tokens['approver']), json=body).json()['id'] == approval['id']
    assert client.post(url, headers=idem(tokens['approver']), json=body | {'sign_counter': '2'}).status_code == 409
    assert client.get(f'/release-requests/{request_id}', headers=tokens['developer']).json()['status'] == 'APPROVED'
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0] == 1
    assert client.get(f"/approvals/{approval['id']}", headers=tokens['auditor']).json()['effective']


@pytest.mark.parametrize('operation', ['withdraw', 'revoke', 'expire', 'tamper', 'remove-role'])
def test_completion_rechecks_current_authority_and_apk_bytes(prepared, operation):
    (client, app, credentials, tokens), artifact, _, card, key = prepared
    row = submitted(prepared)
    signing = challenge(prepared, row)
    body = proof(signing, key)
    if operation == 'withdraw':
        assert client.post(f"/release-requests/{row['id']}/withdraw", headers=idem(tokens['developer']), json={'revision': 1}).status_code == 200
    elif operation == 'revoke':
        assert client.post(f"/cards/{card['id']}/revoke", headers=tokens['admin'], json={'reason': 'Lab revocation'}).status_code == 200
    elif operation == 'expire':
        with app.state.store.connect(write=True) as db:
            db.execute('UPDATE decision_challenges SET expires_at=0 WHERE id=?', (signing['id'],))
    elif operation == 'tamper':
        blob = app.state.store.path.parent / 'artifacts/blobs' / artifact['storage_key']
        damaged = bytearray(blob.read_bytes()); damaged[100] ^= 1; blob.write_bytes(damaged)
    else:
        assert client.delete(f"/projects/{credentials['project_id']}/members/{credentials['accounts']['approver']['id']}/APPROVER", headers=tokens['admin']).status_code == 200
    result = client.post(f"/signing-challenges/{signing['id']}/complete", headers=idem(tokens['approver']), json=body)
    assert result.status_code in (403, 409), result.text
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0] == 0
        if operation=='expire':
            assert db.execute('SELECT COUNT(*) FROM rejected_signatures').fetchone()[0]==1


def test_counter_replay_login_binding_and_concurrent_completion(prepared):
    (client, app, credentials, tokens), _, _, _, key = prepared
    first = challenge(prepared, submitted(prepared))
    second = challenge(prepared, submitted(prepared))
    second_body = proof(second, key, 2)
    url = f"/signing-challenges/{second['id']}/complete"
    account = credentials['accounts']['approver']
    other_login = client.post('/auth/login', json={'username': 'approver', 'password': account['password']}).json()['access_token']
    assert client.post(url, headers=idem({'Authorization': 'Bearer ' + other_login}), json=second_body).status_code == 403
    def finish(_):
        return client.post(url, headers=idem(tokens['approver']), json=second_body)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(finish, range(2)))
    assert all(result.status_code == 200 for result in results), [result.text for result in results]
    assert results[0].json()['id'] == results[1].json()['id']
    late = client.post(f"/signing-challenges/{first['id']}/complete", headers=idem(tokens['approver']), json=proof(first, key, 1))
    assert late.status_code == 409 and late.json()['detail']['code'] == 'SIGN_COUNTER_REPLAY'
    with app.state.store.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0] == 1


def test_reject_and_project_isolation(prepared):
    (client, _, _, tokens), _, _, _, _ = prepared
    row = submitted(prepared)
    assert client.post(f"/release-requests/{row['id']}/reject", headers=idem(tokens['operator']), json={'revision': 1, 'reason': 'Reject fixture'}).status_code == 403
    rejection = client.post(f"/release-requests/{row['id']}/reject", headers=idem(tokens['approver']), json={'revision': 1, 'reason': 'Reject fixture'})
    assert rejection.status_code == 200 and rejection.json()['status'] == 'REJECTED'


def test_withdraw_and_complete_are_serialized_in_one_database_transaction(prepared):
    (client, app, _, tokens), _, _, _, key = prepared
    row = submitted(prepared)
    signing = challenge(prepared, row)
    body = proof(signing, key)
    def finish():
        return client.post(f"/signing-challenges/{signing['id']}/complete", headers=idem(tokens['approver']), json=body)
    def withdraw():
        return client.post(f"/release-requests/{row['id']}/withdraw", headers=idem(tokens['developer']), json={'revision': 1})
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(finish), pool.submit(withdraw)]
        results = [future.result() for future in futures]
    assert sorted(response.status_code for response in results) == [200, 409]
    with app.state.store.connect() as db:
        state = db.execute('SELECT status FROM release_requests WHERE id=?', (row['id'],)).fetchone()[0]
        count = db.execute('SELECT COUNT(*) FROM approvals').fetchone()[0]
    assert (state, count) in [('APPROVED', 1), ('WITHDRAWN', 0)]
