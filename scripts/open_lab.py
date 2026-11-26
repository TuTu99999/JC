"""Open the local multi-role lab UI against the configured development environment."""
import argparse
import base64
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
import webbrowser

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from releasepass.pcsc import PCSC,checked
from releasepass import protocol as wire


def current_card_metadata(reader):
    card=PCSC()
    try:
        card.connect(reader)
        checked(card.transmit(bytes.fromhex('00A4040009')+wire.AID))
        info=wire.decode_info(checked(card.transmit(wire.command(0x10))))
        raw=checked(card.transmit(wire.command(0x13)))
        return info['card_id'],raw[3:19].hex()
    finally: card.close()


def prepare_config():
    from releasepass.dev import main as start_services
    start_services()
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    demo=json.loads((ROOT/'data/demo-card.json').read_text())
    runner=json.loads((ROOT/'data/runner-config.json').read_text())
    checkpoint=json.loads((ROOT/'data/phase36-package.json').read_text())
    config={'tokens':{},'users':{},'pairing':(ROOT/'data/bridge-token.txt').read_text().strip(),
            'project_id':credentials['project_id'],'card_id':demo['card_id'],'reader':demo['reader'],'runner_id':runner['id']}
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=15) as client:
        try:
            for name in ('admin','developer','approver','operator','auditor'):
                response=client.post('/auth/login',json={'username':name,'password':credentials['accounts'][name]['password']})
                response.raise_for_status()
                config['tokens'][name]=response.json()['access_token']
                config['users'][name]=credentials['accounts'][name]['id']
            headers={'Authorization':'Bearer '+config['tokens']['operator']}
            response=client.get('/artifacts',params={'project_id':config['project_id']},headers=headers)
            response.raise_for_status()
            config['artifacts']=[row for row in response.json() if row['package_name']==checkpoint['package']]
            environments=client.get(f"/projects/{config['project_id']}/environments",headers=headers)
            environments.raise_for_status()
            devices=[]
            for environment in environments.json():
                response=client.get(f"/environments/{environment['id']}/devices",headers=headers)
                response.raise_for_status()
                devices.extend(response.json())
            matching=[row for row in devices if row['runner_id']==runner['id'] and row['serial']==checkpoint['serial']]
            if len(matching)!=1 or not config['artifacts']:
                raise RuntimeError('Run scripts/phase36_acceptance.py once to prepare the lab artifacts and target.')
            config['device']=matching[0]
            try:
                card_id,salt=current_card_metadata(demo['reader'])
                if card_id==demo['card_id'] and demo.get('salt_hex')==salt:
                    config['pin']=demo['pin']
            except Exception:
                # An existing app may own the reader. Opening the lab stays read-only.
                pass
        except BaseException:
            for token in config['tokens'].values():
                client.post('/auth/logout',headers={'Authorization':'Bearer '+token})
            raise
    return config


def prepare_launch():
    config=prepare_config()
    encoded=base64.urlsafe_b64encode(json.dumps(config,ensure_ascii=False).encode()).decode()
    return 'http://127.0.0.1:8000/demo/lab.html#'+urlencode({'launch':encoded})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--print-launch',action='store_true',help='Emit private launch JSON for a local browser integration')
    args=parser.parse_args()
    if args.print_launch:
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            url=prepare_launch()
        print(json.dumps({'url':url}))
        return
    url=prepare_launch()
    if not webbrowser.open(url,new=2):
        raise RuntimeError('The browser could not open the lab.')
    print('Requested ReleasePass lab at http://127.0.0.1:8000/demo/lab.html')


if __name__=='__main__': main()
