"""Verify the ACTIVE demo card through normal restart commands and live APIs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releasepass import protocol as wire
from releasepass.pcsc import DEFAULT_READER, PCSC, checked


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
        before = snapshot()
        demo = json.loads((ROOT / 'data/demo-card.json').read_text())
        assert before['card_id'] == demo['card_id']
        old_pid = json.loads(status_path.read_text())['vm_pid']
        for action in ('stop', 'start'):
            result = subprocess.run(
                [sys.executable, '-m', 'releasepass.oracle_runtime', action],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            if result.returncode:
                raise RuntimeError(f'Oracle {action} failed. {result.stderr[-500:]}')
        after = snapshot()
        new_pid = json.loads(status_path.read_text())['vm_pid']
        assert new_pid != old_pid
        assert before == after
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
