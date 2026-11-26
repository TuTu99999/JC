"""Exercise live backend + bridge + the configured virtual card reader.

Creates a dedicated diagnostic approver, then revokes its test card. Never
resets/re-personalizes an existing card. PIN/passwords/tokens are not reported.
"""
import json
from pathlib import Path
import secrets
import sys
import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releasepass.pcsc import DEFAULT_READER


def run():
    report = {'transport': 'live HTTP + Windows PC/SC', 'reader': DEFAULT_READER,
              'checks': [], 'passed': False}
    credentials = json.loads((ROOT / 'data/demo-credentials.json').read_text())
    pairing = (ROOT / 'data/bridge-token.txt').read_text().strip()
    tokens = []
    owner_headers = None
    connected = False
    with httpx.Client(timeout=30, trust_env=False) as client:
        def request(base, method, path, headers=None, body=None, expected=200):
            response = client.request(method, base + path, headers=headers, json=body)
            if response.status_code != expected:
                # Do not include request bodies or successful token responses.
                detail = response.json().get('detail', {})
                raise RuntimeError(f'{method} {path}: HTTP {response.status_code}, expected {expected}; {detail}')
            return response.json()

        api = lambda method, path, **kw: request('http://127.0.0.1:8000', method, path, **kw)
        bridge = lambda method, path, **kw: request('http://127.0.0.1:8765', method, path, **kw)

        def passed(name):
            report['checks'].append({'name': name, 'passed': True})

        def login(name, password):
            result = api('POST', '/auth/login', body={'username': name, 'password': password})
            headers = {'Authorization': 'Bearer ' + result['access_token']}
            tokens.append(headers)
            return headers

        try:
            assert bridge('GET', '/health')['transport'] == 'windows-pcsc'
            admin = login('admin', credentials['accounts']['admin']['password'])
            owner_headers = admin | {'X-Bridge-Token': pairing}
            info = bridge('POST', '/connect', headers=owner_headers,
                          body={'reader': DEFAULT_READER})
            connected = True
            if info['personalized']:
                raise RuntimeError('Native flow requires a blank JCIDE card; existing identity was left unchanged.')
            username = 'native_' + secrets.token_hex(5)
            password = secrets.token_urlsafe(24)
            pin = ''.join(secrets.choice('0123456789') for _ in range(8))
            wrong_pin = str((int(pin[0]) + 1) % 10) + pin[1:]
            user = api('POST', '/users', headers=admin,
                       body={'username': username, 'password': password}, expected=201)
            api('POST', f"/projects/{credentials['project_id']}/members", headers=admin,
                body={'user_id': user['id'], 'role': 'APPROVER'})
            approver = login(username, password)
            passed('create_diagnostic_user_and_grant_approver')
            ticket = bridge('POST', '/enrollments/prepare', headers=owner_headers, body={'user_id': user['id']})
            card = bridge('POST', '/enrollments/personalize', headers=owner_headers,
                          body={'enrollment_id': ticket['id'], 'pin': pin})
            connected = False
            report['card_id'] = card['id']
            passed('native_personalize_and_backend_verify_enrollment_proof')
            # Local secret checkpoint permits later PIN/restart checks; not in reports.
            (ROOT / 'data/native-flow-checkpoint.json').write_text(json.dumps({
                'username': username, 'password': password, 'pin': pin,
                'user_id': user['id'], 'card_id': card['id'],
                'public_key_hex': card['public_key_hex'],
            }, indent=2), encoding='utf-8')
            owner_headers = approver | {'X-Bridge-Token': pairing}
            bridge('POST', '/connect', headers=owner_headers,
                   body={'reader': DEFAULT_READER})
            connected = True
            wrong = bridge('POST', '/verify-pin', headers=owner_headers,
                           body={'pin': wrong_pin}, expected=400)
            assert wrong['detail']['code'] == 'PIN_INVALID' and wrong['detail']['retries'] == 2
            passed('wrong_pin_decrements_retry_counter')
            verified = bridge('POST', '/verify-pin', headers=owner_headers, body={'pin': pin})
            assert verified['verified']
            session = bridge('GET', '/session', headers=owner_headers)
            assert session['backend_authenticated'] and session['retries'] == 3
            passed('correct_pin_and_native_card_challenge_proof')
            bridge('POST', '/disconnect', headers=owner_headers)
            connected = False
            reset_info = bridge('POST', '/connect', headers=owner_headers,
                                body={'reader': DEFAULT_READER})
            connected = True
            assert reset_info['personalized'] and not reset_info['verified']
            assert not bridge('GET', '/session', headers=owner_headers)['backend_authenticated']
            passed('reset_preserves_identity_and_clears_authentication')
            bridge('POST', '/verify-pin', headers=owner_headers, body={'pin': pin})
            api('POST', f"/cards/{card['id']}/revoke", headers=admin, body={'reason': 'Native JCIDE diagnostic flow'})
            bridge('GET', '/session', headers=owner_headers, expected=401)
            connected = False
            passed('revoke_invalidates_live_session_and_disconnects_card')
            bridge('POST', '/connect', headers=owner_headers,
                   body={'reader': DEFAULT_READER})
            connected = True
            bridge('POST', '/verify-pin', headers=owner_headers, body={'pin': pin}, expected=409)
            passed('revoked_card_cannot_authenticate_again')
            report['passed'] = True
        except Exception as error:
            report['error'] = str(error)
        finally:
            if connected and owner_headers:
                try:
                    bridge('POST', '/disconnect', headers=owner_headers)
                except Exception:
                    pass
            for token in tokens:
                try:
                    api('POST', '/auth/logout', headers=token)
                except Exception:
                    pass
    report_name = 'oracle-native-flow.json' if DEFAULT_READER.startswith('Oracle ') else 'native-flow.json'
    (ROOT / 'build/reports' / report_name).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report['passed']


if __name__ == '__main__':
    sys.exit(0 if run() else 1)
