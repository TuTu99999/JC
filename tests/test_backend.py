import concurrent.futures
import json
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import hashes
from releasepass import protocol as wire
from releasepass.store import now

def enroll(api,key=None):
    client,app,creds,tokens=api
    r=client.post('/cards/enrollments',headers=tokens['admin'],json={'user_id':creds['accounts']['approver']['id']})
    assert r.status_code==201,r.text
    ticket=r.json(); key=key or ec.generate_private_key(ec.SECP256R1())
    proof=key.sign(wire.PROOF_DOMAIN+bytes.fromhex(ticket['ticket_hex']),ec.ECDSA(hashes.SHA256()))
    body={'public_key_hex':wire.public_point(key.public_key()).hex(),'signature_hex':proof.hex()}
    r=client.post(f"/cards/enrollments/{ticket['id']}/complete",headers=tokens['admin'],json=body)
    assert r.status_code==200,r.text
    return r.json(),key,ticket,body

def authenticate(api,card,key,headers=None):
    client,_,_,tokens=api; headers=headers or tokens['approver']
    r=client.post(f"/cards/{card['id']}/auth-challenges",headers=headers); assert r.status_code==200,r.text
    challenge=r.json()
    signature=key.sign(wire.AUTH_PROOF_DOMAIN+bytes.fromhex(challenge['ticket_hex']),ec.ECDSA(hashes.SHA256())).hex()
    return challenge,{'signature_hex':signature}

def test_roles_and_account_isolation(api):
    c,app,creds,t=api
    assert c.get('/users').status_code==401
    for name in ('developer','approver','operator','auditor'):
        assert c.get('/users',headers=t[name]).status_code==403
        assert c.post('/projects',headers=t[name],json={'name':'bad'}).status_code==403
    assert c.get('/me',headers=t['admin']).json()['memberships']==[]
    assert c.post('/cards/enrollments',headers=t['admin'],json={'user_id':creds['accounts']['admin']['id']}).status_code==403
    assert c.post('/users',headers=t['admin'],json={'username':'member2','password':'LongTestPassword123!'}).status_code==201
    assert c.get('/projects',headers=t['approver']).json()[0]['id']==creds['project_id']

def test_enrollment_signature_idempotency_and_reissue(api):
    c,app,creds,t=api
    card,key,ticket,body=enroll(api)
    assert c.post(f"/cards/enrollments/{ticket['id']}/complete",headers=t['admin'],json=body).json()['id']==card['id']
    forged=dict(body,signature_hex='00'*70)
    assert c.post(f"/cards/enrollments/{ticket['id']}/complete",headers=t['admin'],json=forged).status_code==400
    replacement,_,_,_=enroll(api)
    cards=c.get('/cards',headers=t['approver']).json()
    assert [(r['id'],r['status']) for r in cards].count((card['id'],'REVOKED'))==1
    assert replacement['key_version']==card['key_version']+1
    assert sum(r['status']=='ACTIVE' for r in cards)==1
    wire.verify(bytes.fromhex(card['public_key_hex']),bytes.fromhex(body['signature_hex']),wire.PROOF_DOMAIN+bytes.fromhex(ticket['ticket_hex']))

def test_wrong_owner_bad_signature_and_one_time_proof(api):
    c,app,creds,t=api; card,key,_,_=enroll(api)
    assert c.post(f"/cards/{card['id']}/auth-challenges",headers=t['developer']).status_code==403
    challenge,proof=authenticate(api,card,key)
    url=f"/card-auth-challenges/{challenge['id']}/complete"
    assert c.post(url,headers=t['developer'],json=proof).status_code==403
    assert c.post(url,headers=t['approver'],json={'signature_hex':'00'*70}).status_code==400
    r=c.post(url,headers=t['approver'],json=proof); assert r.status_code==200
    session={**t['approver'],'X-Card-Session':r.json()['card_session_token']}
    assert c.get(f"/cards/{card['id']}/access",headers=session).status_code==200
    assert c.post(url,headers=t['approver'],json=proof).status_code==409

def test_revoke_invalidates_existing_sessions_and_challenges(api):
    c,app,creds,t=api; card,key,_,_=enroll(api)
    challenge,proof=authenticate(api,card,key)
    result=c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers=t['approver'],json=proof).json()
    pending,pending_proof=authenticate(api,card,key)
    assert c.post(f"/cards/{card['id']}/revoke",headers=t['operator'],json={'reason':'Lost card'}).status_code==403
    assert c.post(f"/cards/{card['id']}/revoke",headers=t['admin'],json={'reason':'Lost card'}).status_code==200
    assert c.get(f"/cards/{card['id']}/access",headers={**t['approver'],'X-Card-Session':result['card_session_token']}).status_code==401
    assert c.post(f"/card-auth-challenges/{pending['id']}/complete",headers=t['approver'],json=pending_proof).status_code==409
    assert c.get(f"/cards/{card['id']}",headers=t['admin']).json()['public_key_hex']==card['public_key_hex']

def test_expiry_role_removal_and_logout(api):
    c,app,creds,t=api; card,key,_,_=enroll(api)
    challenge,proof=authenticate(api,card,key)
    with app.state.store.connect(write=True) as db: db.execute('UPDATE auth_challenges SET expires_at=? WHERE id=?',(now()-1,challenge['id']))
    assert c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers=t['approver'],json=proof).status_code==409
    challenge,proof=authenticate(api,card,key)
    assert c.delete(f"/projects/{creds['project_id']}/members/{creds['accounts']['approver']['id']}/APPROVER",headers=t['admin']).status_code==200
    assert c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers=t['approver'],json=proof).status_code==403
    assert c.post('/auth/logout',headers=t['approver']).status_code==200
    assert c.get('/me',headers=t['approver']).status_code==401

def test_concurrent_proof_consumption(api):
    c,app,creds,t=api; card,key,_,_=enroll(api); challenge,proof=authenticate(api,card,key)
    def complete(_): return c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers=t['approver'],json=proof).status_code
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(complete,range(2)))
    assert sorted(statuses)==[200,409]
    with app.state.store.connect() as db: assert db.execute('SELECT COUNT(*) FROM card_sessions').fetchone()[0]==1

def test_sensitive_validation_login_throttling_and_audit(api):
    c,app,creds,t=api
    secret='DO-NOT-ECHO-THIS-SECRET'
    r=c.post('/users',headers=t['admin'],json={'username':'!','password':secret})
    assert r.status_code==422 and secret not in r.text
    for _ in range(5): assert c.post('/auth/login',json={'username':'nonexistent','password':secret}).status_code==401
    assert c.post('/auth/login',json={'username':'nonexistent','password':secret}).status_code==429
    rows=c.get('/audit-events',headers=t['admin']).json()
    assert rows and all(row['correlation_id'] for row in rows)
    assert secret not in json.dumps(rows)
    assert c.get('/audit-events',headers=t['developer']).status_code==403

def test_session_bound_to_login_and_disabled_account(api):
    c,app,creds,t=api;card,key,_,_=enroll(api)
    challenge,proof=authenticate(api,card,key)
    account=creds['accounts']['approver']
    other_login=c.post('/auth/login',json={'username':'approver','password':account['password']}).json()['access_token']
    assert c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers={'Authorization':'Bearer '+other_login},json=proof).status_code==403
    assert c.post('/users',headers=t['admin'],json={'username':'newadmin','password':'TestPassword12345','is_admin':True}).status_code==422
    assert c.post(f"/users/{account['id']}/state",headers=t['admin'],json={'active':False}).status_code==200
    assert c.get('/me',headers=t['approver']).status_code==401
    assert c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers={'Authorization':'Bearer '+other_login},json=proof).status_code==401

def test_enrollment_expiry_and_session_expiry(api):
    c,app,creds,t=api;card,key,ticket,body=enroll(api)
    challenge,proof=authenticate(api,card,key)
    response=c.post(f"/card-auth-challenges/{challenge['id']}/complete",headers=t['approver'],json=proof)
    session=response.json()['card_session_token']
    with app.state.store.connect(write=True) as db: db.execute('UPDATE card_sessions SET expires_at=?',(now()-1,))
    assert c.get(f"/cards/{card['id']}/access",headers=t['approver']|{'X-Card-Session':session}).status_code==401
    ticket=c.post('/cards/enrollments',headers=t['admin'],json={'user_id':creds['accounts']['approver']['id']}).json()
    another=ec.generate_private_key(ec.SECP256R1())
    body={'public_key_hex':wire.public_point(another.public_key()).hex(),'signature_hex':another.sign(wire.PROOF_DOMAIN+bytes.fromhex(ticket['ticket_hex']),ec.ECDSA(hashes.SHA256())).hex()}
    with app.state.store.connect(write=True) as db:db.execute('UPDATE enrollments SET expires_at=? WHERE id=?',(now()-1,ticket['id']))
    assert c.post(f"/cards/enrollments/{ticket['id']}/complete",headers=t['admin'],json=body).status_code==409
    assert c.get(f"/cards/{card['id']}",headers=t['admin']).json()['status']=='ACTIVE'
