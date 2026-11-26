"""Provision a blank Oracle card for the local demo approver."""
from pathlib import Path
import json
import secrets
import httpx
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releasepass.pcsc import DEFAULT_READER


def main(keep_demo_pin=False, profile_file=None):
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    pairing=(ROOT/'data/bridge-token.txt').read_text().strip()
    tokens=[]
    active=None
    with httpx.Client(timeout=30,trust_env=False) as client:
        def call(base,method,path,headers=None,body=None):
            response=client.request(method,base+path,headers=headers,json=body)
            if response.status_code>=400:
                raise RuntimeError(f'{method} {path}: HTTP {response.status_code}; '+str(response.json().get('detail',{})))
            return response.json()
        api=lambda method,path,**kw:call('http://127.0.0.1:8000',method,path,**kw)
        bridge=lambda method,path,**kw:call('http://127.0.0.1:8765',method,path,**kw)
        def login(name):
            account=credentials['accounts'][name]
            result=api('POST','/auth/login',body={'username':name,'password':account['password']})
            headers={'Authorization':'Bearer '+result['access_token']}
            tokens.append(headers)
            return headers
        try:
            if bridge('GET','/health')['transport']!='windows-pcsc':
                raise RuntimeError('Native Windows PC/SC bridge required.')
            admin=login('admin');active=admin|{'X-Bridge-Token':pairing}
            info=bridge('POST','/connect',headers=active,body={'reader':DEFAULT_READER})
            if info['personalized']:
                raise RuntimeError('Existing card identity was left unchanged; this helper only provisions a blank virtual card.')
            ticket=bridge('POST','/enrollments/prepare',headers=active,body={'user_id':credentials['accounts']['approver']['id']})
            pin=''.join(secrets.choice('0123456789') for _ in range(8))
            if keep_demo_pin:
                pin=json.loads((ROOT/'data/demo-card.json').read_text())['pin']
                if not pin.isascii() or not pin.isdigit() or not 6<=len(pin)<=12:
                    raise RuntimeError('Existing local demo PIN has an invalid format.')
            profile={'display_name':'Người duyệt demo','employee_code':'RP-DEMO-001',
                     'email':'approver@example.test','department':'ReleasePass Lab'}
            if profile_file:
                profile=json.loads(Path(profile_file).read_text(encoding='utf-8'))['profile']
            card=bridge('POST','/enrollments/personalize',headers=active,body={'enrollment_id':ticket['id'],'pin':pin,
                'profile':profile})
            active=None
            (ROOT/'data/demo-card.json').write_text(json.dumps({'username':'approver','pin':pin,'card_id':card['id'],
                'reader':DEFAULT_READER,'note':'Local demo secret.'},indent=2),encoding='utf-8')
            approver=login('approver');active=approver|{'X-Bridge-Token':pairing}
            bridge('POST','/connect',headers=active,body={'reader':DEFAULT_READER})
            assert bridge('POST','/verify-pin',headers=active,body={'pin':pin})['verified']
            assert bridge('GET','/session',headers=active)['backend_authenticated']
            demo_path=ROOT/'data/demo-card.json'
            current=json.loads(demo_path.read_text())
            current['salt_hex']=bridge('GET','/storage',headers=active)['salt_hex']
            demo_path.write_text(json.dumps(current,indent=2),encoding='utf-8')
            print(json.dumps({'status':'ACTIVE','owner':'approver','card_id':card['id'],
                'native_authentication_verified':True,'pin_file':'data/demo-card.json'}))
        finally:
            if active:
                try:bridge('POST','/disconnect',headers=active)
                except Exception:pass
            for headers in tokens:
                try:api('POST','/auth/logout',headers=headers)
                except Exception:pass


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--keep-demo-pin',action='store_true',help='Keep the local dev PIN when provisioning a new blank demo card')
    parser.add_argument('--profile-file',type=Path,help='Restore contact profile from a saved local card export when provisioning')
    args=parser.parse_args()
    main(args.keep_demo_pin,args.profile_file)
