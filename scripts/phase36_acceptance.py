"""Live Oracle/PCSC + HTTP + Android Emulator release, rollback and revocation acceptance."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import uuid

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from releasepass import protocol as wire
from releasepass.apk import inspect_apk
from releasepass.runner import LocalRunner
from scripts.android_probe import build


def main(serial='emulator-5554',keep_card_settings=False):
    os.environ.setdefault('ANDROID_USER_HOME',str(ROOT/'data/android-user'))
    os.environ.setdefault('ANDROID_SDK_HOME',str(ROOT/'data/android-home'))
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    card_path=ROOT/'data/demo-card.json'
    demo_card=json.loads(card_path.read_text())
    checkpoint=ROOT/'data/phase36-package.json'
    if checkpoint.exists():
        package=json.loads(checkpoint.read_text())['package']
    else:
        previous_report=ROOT/'build/reports/phase36-live.json'
        previous=json.loads(previous_report.read_text()) if previous_report.exists() else {}
        package=previous.get('package') if previous.get('passed') and previous.get('serial')==serial else None
        if not package:
            package='com.releasepass.lab.p'+secrets.token_hex(4)
        checkpoint.write_text(json.dumps({'package':package,'serial':serial}),encoding='utf-8')
    fixtures=build(package=package,output_dir=ROOT/'build/phase36-apks'/package)
    checks=[]
    tokens={}
    connected=False
    prepared_approvals=[]
    pairing=(ROOT/'data/bridge-token.txt').read_text().strip()
    runner=None
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=60,trust_env=False) as api, \
            httpx.Client(base_url='http://127.0.0.1:8765',timeout=30,trust_env=False) as bridge:
        def call(client,method,path,headers=None,body=None,**kwargs):
            response=client.request(method,path,headers=headers,json=body,**kwargs)
            if response.status_code>=400:
                raise RuntimeError(f'{method} {path} HTTP {response.status_code}: '+str(response.json().get('detail',{}).get('code','REJECTED')))
            return response.json()
        def mutation(name):
            return tokens[name]|{'Idempotency-Key':str(uuid.uuid4())}
        try:
            for name in ('admin','developer','approver','operator','auditor'):
                result=call(api,'POST','/auth/login',body={'username':name,'password':credentials['accounts'][name]['password']})
                tokens[name]={'Authorization':'Bearer '+result['access_token']}
            user=tokens['approver']|{'X-Bridge-Token':pairing}
            info=call(bridge,'POST','/connect',headers=user,body={'reader':demo_card['reader']})
            connected=True
            assert info['card_id']==demo_card['card_id']
            call(bridge,'POST','/verify-pin',headers=user,body={'pin':demo_card['pin']})
            if keep_card_settings:
                new_pin=demo_card['pin']
                checks.append({'check':'native_card_authentication_existing_pin_preserved','passed':True})
            else:
                profile={'display_name':'Nguyễn An · Lab','email':'approver@example.test','department':'Kiểm thử phát hành'}
                call(bridge,'POST','/profile',headers=user,body=profile)
                call(bridge,'POST','/profile/sync',headers=user)
                new_pin=''.join(secrets.choice('0123456789') for _ in range(8))
                call(bridge,'POST','/change-pin',headers=user,body={'old_pin':demo_card['pin'],'new_pin':new_pin})
                connected=False
                demo_card['pin']=new_pin
                temporary=card_path.with_suffix('.tmp')
                temporary.write_text(json.dumps(demo_card,indent=2),encoding='utf-8')
                temporary.replace(card_path)
                call(bridge,'POST','/connect',headers=user,body={'reader':demo_card['reader']})
                connected=True
                call(bridge,'POST','/verify-pin',headers=user,body={'pin':new_pin})
                assert call(bridge,'GET','/profile',headers=user)['profile']['display_name']==profile['display_name']
                demo_card['salt_hex']=call(bridge,'GET','/storage',headers=user)['salt_hex']
                temporary=card_path.with_suffix('.tmp')
                temporary.write_text(json.dumps(demo_card,indent=2),encoding='utf-8')
                temporary.replace(card_path)
                checks.append({'check':'native_profile_update_sync_and_pin_rotation','passed':True})
            project=credentials['project_id']
            metadata=inspect_apk(fixtures['fixtures'][0]['file'])
            call(api,'PUT',f'/projects/{project}/apk-policy',headers=tokens['admin'],body={
                'package_name':package,'certificate_sha256':metadata['certificate_sha256']})
            environment=call(api,'POST',f'/projects/{project}/environments',headers=mutation('admin'),body={'name':'Oracle phase 3–6 lab'})
            # Reuse the registered serial on repeated acceptance runs while retaining its history.
            from releasepass.store import Store
            with Store(ROOT/'data/releasepass.db').connect() as db:
                existing=db.execute('SELECT * FROM devices WHERE serial=?',(serial,)).fetchone()
                if existing:
                    device=dict(existing)
                    environment=call(api,'GET',f'/environments/{device["environment_id"]}/devices',headers=tokens['admin'])
                    environment={'id':device['environment_id']}
                else:
                    device=None
            if device is None:
                device=call(api,'POST',f'/environments/{environment["id"]}/devices',headers=mutation('admin'),body={'name':'Pixel 7 lab','serial':serial})
            config=call(api,'POST','/runners',headers=mutation('admin'),body={'name':'ReleasePass local Windows runner'})
            (ROOT/'data/runner-config.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
            call(api,'POST',f'/devices/{device["id"]}/runner',headers=tokens['admin'],body={'runner_id':config['id']})
            artifacts=[]
            for fixture in fixtures['fixtures']:
                response=api.post('/artifacts',params={'project_id':project},headers=mutation('developer')|{'Content-Type':'application/octet-stream'},content=Path(fixture['file']).read_bytes())
                response.raise_for_status()
                artifacts.append(response.json())
            checks.append({'check':'apk_signature_metadata_server_hash_and_policy','passed':True})
            runner=LocalRunner(config)

            def create_request(artifact,rollback_target=None):
                if rollback_target:
                    row=call(api,'POST','/rollback-requests',headers=mutation('developer'),body={
                        'target_deployment_id':rollback_target,'approver_id':credentials['accounts']['approver']['id'],'reason':'Rollback to signed lab v1'})
                else:
                    row=call(api,'POST','/release-requests',headers=mutation('developer'),body={
                        'project_id':project,'artifact_id':artifact['id'],'environment_id':environment['id'],'device_id':device['id'],
                        'approver_id':credentials['accounts']['approver']['id'],'reason':'Native Oracle release acceptance'})
                return call(api,'POST',f'/release-requests/{row["id"]}/submit',headers=mutation('developer'),body={'revision':row['revision']})

            def approve(row):
                challenge=call(api,'POST',f'/release-requests/{row["id"]}/signing-challenges',headers=mutation('approver'),body={'revision':row['revision'],'card_id':demo_card['card_id']})
                result=call(bridge,'POST','/decisions/sign',headers=user,body={'challenge_id':challenge['id'],'pin':new_pin})
                assert result['backend_accepted']
                approval=result['approval']
                card=call(api,'GET',f'/cards/{demo_card["card_id"]}',headers=tokens['approver'])
                wire.verify(bytes.fromhex(card['public_key_hex']),bytes.fromhex(approval['signature_hex']),bytes.fromhex(approval['signing_input_hex']))
                return approval

            def deploy(approval):
                job=call(api,'POST','/deployments/prepare',headers=mutation('operator'),body={'approval_id':approval['id'],'runner_id':config['id']})
                prepared_approvals.append(approval['id'])
                result=runner.run(job['id'])
                assert result['status']=='SUCCEEDED',result
                assert runner.run(job['id'])['status']=='SUCCEEDED'
                status=call(api,'GET',f'/approvals/{approval["id"]}',headers=tokens['operator'])
                assert status['status']=='CONSUMED'
                return result

            deployed=[]
            for artifact in artifacts:
                approval=approve(create_request(artifact))
                job=deploy(approval)
                deployed.append(job)
                checks.append({'check':'native_signed_install_v'+str(artifact['version_code']),'passed':True,
                               'deployment_id':job['id'],'installed_sha256':job['observed_hash']})
            rollback_approval=approve(create_request(artifacts[0],deployed[0]['id']))
            assert rollback_approval['descriptor']['action']==2
            rollback=deploy(rollback_approval)
            checks.append({'check':'separately_signed_rollback_v2_to_v1','passed':True,
                           'deployment_id':rollback['id'],'installed_sha256':rollback['observed_hash']})
            pending=approve(create_request(artifacts[1]))
            cancel=call(api,'POST',f'/approvals/{pending["id"]}/revocation-challenges',headers=mutation('approver'),body={'card_id':demo_card['card_id'],'reason':'Cancel lab release before installation'})
            result=call(bridge,'POST','/decisions/sign',headers=user,body={'challenge_id':cancel['id'],'pin':new_pin})
            assert result['approval']['kind']=='REVOCATION'
            response=api.post('/deployments/prepare',headers=mutation('operator'),json={'approval_id':pending['id'],'runner_id':config['id']})
            assert response.status_code==409
            checks.append({'check':'native_signed_revocation_blocks_install','passed':True})
            history=call(api,'GET',f'/devices/{device["id"]}/deployments',headers=tokens['auditor'])
            assert history['current_deployment_id']==rollback['id']
            export=api.get(f'/projects/{project}/history.csv',headers=tokens['auditor'])
            assert export.status_code==200 and rollback['id'] in export.text
            checks.append({'check':'auditor_device_history_and_csv_export','passed':True})
            receipts=call(bridge,'GET','/receipts',headers=user)
            checks.append({'check':'encrypted_card_receipts_readable','passed':receipts['total']>=5,'receipt_count':receipts['total']})
            report={'provider':'Oracle JCDK Simulator 26.0','transport':'Windows PC/SC T=1','serial':serial,
                    'package':package,'card_id':demo_card['card_id'],'checks':checks,'passed':all(check['passed'] for check in checks)}
            (ROOT/'build/reports/phase36-live.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            print(json.dumps(report,indent=2))
        finally:
            for approval_id in prepared_approvals:
                # A failed preflight has not spent the approval. Cancel this lab
                # approval explicitly so a following acceptance can use the device.
                try:
                    response=api.get(f'/approvals/{approval_id}',headers=tokens['admin'])
                    if response.status_code==200 and response.json()['status']=='ISSUED':
                        api.post(f'/approvals/{approval_id}/emergency-revoke',headers=tokens['admin'],json={'reason':'Acceptance ended during preflight; cancel this lab approval'})
                except httpx.HTTPError:
                    pass
            if runner:
                runner.close()
            if connected:
                try:
                    bridge.post('/disconnect',headers=tokens['approver']|{'X-Bridge-Token':pairing})
                except httpx.HTTPError:
                    pass
            for headers in tokens.values():
                try:
                    api.post('/auth/logout',headers=headers)
                except httpx.HTTPError:
                    pass


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--serial',default='emulator-5554')
    parser.add_argument('--keep-card-settings',action='store_true',help='Keep the existing PIN/profile during live release acceptance')
    args=parser.parse_args()
    main(args.serial,args.keep_card_settings)
