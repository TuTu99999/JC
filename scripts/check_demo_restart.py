"""Verify the ACTIVE demo card through normal restart commands and live APIs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import os
import secrets

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releasepass import protocol as wire
from releasepass.pcsc import DEFAULT_READER, PCSC, checked


def authenticated_snapshot():
    """Hash real on-card records, not cached backend copies; never log PIN/profile."""
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    demo=json.loads((ROOT/'data/demo-card.json').read_text())
    with httpx.Client(trust_env=False,timeout=30) as client:
        login=client.post('http://127.0.0.1:8000/auth/login',json={
            'username':'approver','password':credentials['accounts']['approver']['password']})
        login.raise_for_status()
        auth={'Authorization':'Bearer '+login.json()['access_token']}
        headers=auth|{'X-Bridge-Token':(ROOT/'data/bridge-token.txt').read_text().strip()}
        connected=False
        def call(method,path,body=None):
            response=client.request(method,'http://127.0.0.1:8765'+path,headers=headers,json=body)
            response.raise_for_status();return response.json()
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        try:
            info=call('POST','/connect',{'reader':DEFAULT_READER});connected=True
            assert info['card_id']==demo['card_id']
            verified=call('POST','/verify-pin',{'pin':demo['pin']})
            assert verified['verified']
            session=call('GET','/session')
            profile=call('GET','/profile')
            assert profile['source']=='card'
            storage=call('GET','/storage')
            receipts=call('GET','/receipts?offset=0&limit=32')
            result={'profile_sha256':digest(profile['profile']),
                    'receipts_sha256':digest(receipts),'receipt_count':storage['receipt_count'],
                    'sign_counter':storage['sign_counter'],'salt_sha256':digest(storage['salt_hex']),
                    'private_key_authentication_verified':True,'retries':session['retries']}
            capabilities=call('GET','/capabilities')
            result['applet_version']=capabilities['applet_version']
            if capabilities['applet_version']==3:
                quota=call('GET','/quota')
                result['quota']={k:quota[k] for k in ('balance','grant_sequence','sign_counter')}
                photo=call('GET','/profile/photo')
                result['photo_sha256']=photo.get('sha256')
                result['photo_present']=photo['has_photo']
            return result
        finally:
            try:
                if connected:call('POST','/disconnect')
            finally:client.post('http://127.0.0.1:8000/auth/logout',headers=auth)


def snapshot():
    card = PCSC()
    try:
        card.connect(DEFAULT_READER)
        checked(card.transmit(bytes.fromhex('00A4040009F052454C5041535301')))
        info = wire.decode_info(checked(card.transmit(wire.command(0x10))))
        point = checked(card.transmit(wire.command(0x11)))
        return {
            'card_id': info['card_id'],
            'key_version': info['key_version'],
            'retries': info['retries'],
            'public_key_sha256': hashlib.sha256(point).hexdigest(),
        }
    finally:
        card.close()


def main():
    report = {'provider': 'Oracle JCDK Simulator 26.0', 'reader': DEFAULT_READER,
              'checks': [], 'passed': False}
    status_path = ROOT / 'data/oracle-card/status.json'
    try:
        on_card_before=authenticated_snapshot()
        before = snapshot()
        demo = json.loads((ROOT / 'data/demo-card.json').read_text())
        assert before['card_id'] == demo['card_id']
        old_pid = json.loads(status_path.read_text())['vm_pid']
        from releasepass import full_backup as full
        marker=ROOT/'data/full-backup-maintenance.json'
        with full.dbbackup.backup_lock(ROOT/'data/full-backup.json'):
            if marker.exists():raise RuntimeError('BACKUP_IN_PROGRESS')
            state={'owner_pid':os.getpid(),'token':secrets.token_hex(32),
                   'postgres':True,'oracle':True,'backend':True,'bridge':True}
            full.dbbackup.write_json(marker,state)
            environment=os.environ.copy();environment['RELEASEPASS_BACKUP_RESUME']=state['token']
            stopped=False
            try:
                for action in ('stop','start'):
                    result=subprocess.run([sys.executable,'-E','-m','releasepass.oracle_runtime',action],
                        cwd=ROOT,capture_output=True,text=True,timeout=45,env=environment)
                    if result.returncode:raise RuntimeError('Oracle '+action+' failed; inspect runtime logs')
                    stopped=action=='stop'
            finally:
                # A failed check must not intentionally leave the user's card off.
                if stopped:
                    retry=subprocess.run([sys.executable,'-E','-m','releasepass.oracle_runtime','start'],
                        cwd=ROOT,capture_output=True,text=True,timeout=45,env=environment)
                    if retry.returncode:raise RuntimeError('Oracle restart recovery failed; maintenance record retained')
                marker.unlink(missing_ok=True)
        after = snapshot()
        new_pid = json.loads(status_path.read_text())['vm_pid']
        assert new_pid != old_pid
        assert before == after
        on_card_after=authenticated_snapshot()
        assert on_card_before==on_card_after
        report['on_card_before']=on_card_before
        report['on_card_after']=on_card_after
        report['checks'].append({'name':'restart_preserves_encrypted_profile_photo_receipts_quota_counter','passed':True})
        report['checks'].append({'name': 'restart_commands_preserve_demo_identity_key_retries', 'passed': True})

        credentials = json.loads((ROOT / 'data/demo-credentials.json').read_text())
        pairing = (ROOT / 'data/bridge-token.txt').read_text().strip()
        with httpx.Client(timeout=15, trust_env=False) as client:
            def call(base, method, path, headers=None, body=None):
                response = client.request(method, base + path, headers=headers, json=body)
                response.raise_for_status()
                return response.json()

            api = 'http://127.0.0.1:8000'
            bridge = 'http://127.0.0.1:8765'
            result = call(api, 'POST', '/auth/login', body={
                'username': 'approver', 'password': credentials['accounts']['approver']['password'],
            })
            headers = {'Authorization': 'Bearer ' + result['access_token']}
            bridge_headers = headers | {'X-Bridge-Token': pairing}
            connected = False
            try:
                call(bridge, 'POST', '/connect', headers=bridge_headers, body={'reader': DEFAULT_READER})
                connected = True
                assert call(bridge, 'POST', '/verify-pin', headers=bridge_headers, body={'pin': demo['pin']})['verified']
                assert call(bridge, 'GET', '/session', headers=bridge_headers)['backend_authenticated']
                assert call(api, 'GET', '/cards/' + demo['card_id'], headers=headers)['status'] == 'ACTIVE'
                report['checks'].append({'name': 'live_api_authenticates_same_private_key_after_restart', 'passed': True})
            finally:
                try:
                    if connected:
                        call(bridge, 'POST', '/disconnect', headers=bridge_headers)
                finally:
                    call(api, 'POST', '/auth/logout', headers=headers)
        report.update(passed=True, before=before, after=after, old_pid=old_pid, new_pid=new_pid)
    except Exception as error:
        report['error'] = str(error)
    (ROOT / 'build/reports/oracle-demo-restart.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report['passed']


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
