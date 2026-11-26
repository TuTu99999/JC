"""Local lab acceptance: expire only the dedicated demo key, then rotate through real PC/SC.

The explicit switch permits a controlled fixture deadline in the lab database.
It never changes the Windows clock or exposes an expiry override HTTP endpoint.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import uuid

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from releasepass.store import Store
from releasepass import protocol as wire


def main(simulate_due=False):
    if not simulate_due:
        raise RuntimeError('Use --simulate-demo-deadline to authorize the dedicated local fixture expiry')
    demo=json.loads((ROOT/'data/demo-card.json').read_text())
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    pairing=(ROOT/'data/bridge-token.txt').read_text().strip()
    tokens={}
    connected=False
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=30) as api, httpx.Client(base_url='http://127.0.0.1:8765',trust_env=False,timeout=60) as bridge:
        def call(client,method,path,headers,body=None):
            response=client.request(method,path,headers=headers,**({'json':body} if body is not None else {}))
            if response.status_code>=400:
                raise RuntimeError(response.json().get('detail',{}).get('code','HTTP_ERROR'))
            return response.json()
        try:
            for name in ('admin','approver'):
                result=api.post('/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']})
                result.raise_for_status()
                tokens[name]={'Authorization':'Bearer '+result.json()['access_token']}
            owner=tokens['approver']|{'X-Bridge-Token':pairing}
            info=call(bridge,'POST','/connect',owner,{'reader':demo['reader']})
            connected=True
            if info['card_id']!=demo['card_id']:raise RuntimeError('Unexpected card; fixture was left unchanged')
            before=call(api,'GET',f"/cards/{demo['card_id']}",tokens['approver'])
            call(bridge,'POST','/verify-pin',owner,{'pin':demo['pin']})
            profile=call(bridge,'GET','/profile',owner)
            receipts=call(bridge,'GET','/receipts?limit=32',owner)
            storage=call(bridge,'GET','/storage',owner)
            timestamp=int(time.time())
            with Store(ROOT/'data/releasepass.db').connect(write=True) as db:
                if db.execute("SELECT 1 FROM deployments WHERE status IN ('PREPARED','STARTED','UNKNOWN')").fetchone():
                    raise RuntimeError('Reconcile active jobs before simulating the lab deadline')
                db.execute('UPDATE cards SET key_expires_at=? WHERE id=? AND key_version=?',(timestamp,demo['card_id'],before['key_version']))
                db.execute('UPDATE card_key_history SET expires_at=? WHERE card_id=? AND key_version=?',(timestamp,demo['card_id'],before['key_version']))
                db.execute('INSERT INTO audit(actor_id,action,entity_id,details,created_at,correlation_id) VALUES(?,?,?,?,?,?)',
                           (credentials['accounts']['admin']['id'],'LAB_KEY_DEADLINE_SIMULATED',demo['card_id'],json.dumps({'reason':'Dedicated local demo acceptance','key_version':before['key_version']}),timestamp,str(uuid.uuid4())))
            expired=call(api,'GET',f"/cards/{demo['card_id']}",tokens['approver'])
            assert expired['key_status']=='EXPIRED'
            blocked=api.post(f"/cards/{demo['card_id']}/auth-challenges",headers=tokens['approver'])
            assert blocked.status_code==409 and blocked.json()['detail']['code']=='CARD_KEY_EXPIRED'
            verified=call(bridge,'POST','/verify-pin',owner,{'pin':demo['pin']})
            assert verified['key_rotated']
            after=call(api,'GET',f"/cards/{demo['card_id']}",tokens['approver'])
            assert after['key_version']>before['key_version'] and after['public_key_hex']!=before['public_key_hex']
            assert after['key_status']=='VALID' and after['id']==before['id']
            assert call(bridge,'GET','/profile',owner)==profile
            assert call(bridge,'GET','/receipts?limit=32',owner)==receipts
            renewed_storage=call(bridge,'GET','/storage',owner)
            assert renewed_storage['salt_hex']==storage['salt_hex'] and renewed_storage['sign_counter']==storage['sign_counter']
            history=call(api,'GET',f"/cards/{demo['card_id']}/keys",tokens['approver'])
            keys={row['key_version']:bytes.fromhex(row['public_key_hex']) for row in history}
            for receipt in receipts['receipts']:
                wire.verify(keys[receipt['descriptor']['key_version']],bytes.fromhex(receipt['signature_hex']),wire.signing_input(bytes.fromhex(receipt['descriptor_hex']),int(receipt['sign_counter'])))
            report={'passed':True,'provider':'Oracle JCDK Simulator 26.0','transport':'Windows PC/SC',
                    'old_version':before['key_version'],'new_version':after['key_version'],
                    'card_id_unchanged':True,'pin_unchanged':True,'aes_salt_unchanged':True,
                    'profile_unchanged':True,'receipts_preserved':receipts['total'],'sign_counter_unchanged':True,
                    'old_key_blocked_before_rotation':True,'historical_signatures_verified':True,
                    'fixture_deadline_simulated':True}
            (ROOT/'build/reports/live-key-rotation.json').write_text(json.dumps(report,indent=2))
            print(json.dumps(report,indent=2))
        finally:
            if connected:
                try:call(bridge,'POST','/disconnect',owner)
                except Exception:pass
            for headers in tokens.values():
                try:call(api,'POST','/auth/logout',headers)
                except Exception:pass


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--simulate-demo-deadline',action='store_true')
    main(parser.parse_args().simulate_demo_deadline)
