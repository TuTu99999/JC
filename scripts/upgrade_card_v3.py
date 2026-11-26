"""Explicit live V2-to-V3 demo migration. Preserve old image/CAP and public-key history."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from releasepass import full_backup as full
from releasepass.database_crypto import DatabaseCipher,load_secret
from releasepass.oracle_runtime import start_background,cap_fingerprint


def main():
    candidate=ROOT/'build/card-v3';cap=Path('releasepass/card/javacard/card.cap')
    if not (candidate/cap).exists():raise RuntimeError('BUILD_V3_FIRST')
    stamp=time.strftime('%Y%m%d-%H%M%S')
    recovery=ROOT/'data'/('card-v3-recovery-'+stamp)
    saved=ROOT/'data'/('oracle-card-pre-v3-'+stamp)
    active=ROOT/'data/oracle-card'
    for path in (recovery,saved,active):
        if path.resolve().parent!=(ROOT/'data').resolve():raise RuntimeError('MIGRATION_PATH_INVALID')
    recovery.mkdir()
    username=full.command(['whoami.exe']).decode().strip()
    full.command(['icacls.exe',recovery,'/inheritance:r','/grant:r',username+':(OI)(CI)F','SYSTEM:(OI)(CI)F'])
    report={'passed':False,'recovery':str(recovery),'old_image':str(saved)}
    report_file=ROOT/'build/reports/card-v3-upgrade.json'
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    demo=json.loads((ROOT/'data/demo-card.json').read_text())
    tokens=[];connected=None
    snapshot=full.run(reason='pre-v3-migration')
    report['pre_upgrade_backup']=snapshot['files']
    full.start_service('backend','');full.start_service('bridge','')
    with httpx.Client(timeout=60,trust_env=False) as client:
        def call(base,method,path,headers=None,body=None):
            r=client.request(method,base+path,headers=headers,json=body)
            if r.status_code>=400:raise RuntimeError(f'{method} {path}: {r.status_code} '+str(r.json().get('detail',{}).get('code','FAILED')))
            return r.json()
        api=lambda method,path,**kw:call('http://127.0.0.1:8000',method,path,**kw)
        bridge=lambda method,path,**kw:call('http://127.0.0.1:8765',method,path,**kw)
        def login(name):
            token=api('POST','/auth/login',body={'username':name,'password':credentials['accounts'][name]['password']})
            headers={'Authorization':'Bearer '+token['access_token']};tokens.append(headers);return headers
        try:
            owner=login('approver');pairing={'X-Bridge-Token':(ROOT/'data/bridge-token.txt').read_text().strip()}
            connected=owner|pairing
            info=bridge('POST','/connect',headers=connected,body={'reader':demo['reader']})
            if info['card_id']!=demo['card_id']:raise RuntimeError('DEMO_CARD_MISMATCH')
            version=bridge('GET','/capabilities',headers=connected)['applet_version']
            if version!=2:raise RuntimeError('SOURCE_CARD_MUST_BE_V2')
            verified=bridge('POST','/verify-pin',headers=connected,body={'pin':demo['pin']})
            if not verified['verified']:raise RuntimeError('CURRENT_CARD_NOT_READY')
            profile=bridge('GET','/profile',headers=connected)['profile']
            storage=bridge('GET','/storage',headers=connected)
            point=api('GET',f"/cards/{info['card_id']}",headers=owner)['public_key_hex']
            archived=bridge('POST','/receipts/archive',headers=connected)
            config=json.loads((ROOT/'data/database.json').read_text())
            cipher=DatabaseCipher(load_secret(config['encryption_key']),config['schema'])
            exported={'info':info,'profile':profile,'storage':storage,'public_key_hex':point,'archive':archived}
            (recovery/'v2-export.aesgcm').write_bytes(cipher.encrypt('backup','card-export',(info['card_id'],),json.dumps(exported).encode()))
            shutil.copyfile(ROOT/'data/demo-card.json',recovery/'demo-card-before.json')
            bridge('POST','/disconnect',headers=connected);connected=None
            report['old_card_id']=info['card_id'];report['archived_before_upgrade']=archived['archived']
            with __import__('releasepass.store',fromlist=['Store']).Store(ROOT/'data/releasepass.db').connect() as db:
                if db.execute("SELECT 1 FROM deployments WHERE status IN ('STARTED','UNKNOWN')").fetchone():raise RuntimeError('ACTIVE_DEPLOYMENT_REQUIRES_RECONCILIATION')
            runtime=json.loads(Path(config['runtime']).read_text())
            state={'owner_pid':os.getpid(),'token':os.urandom(32).hex(),'postgres':True,'backend':True,'bridge':True,'oracle':True}
            full.dbbackup.write_json(ROOT/'data/full-backup-maintenance.json',state)
            full.stop_service('bridge');full.stop_service('backend')
            full.command([sys.executable,'-E','-m','releasepass.oracle_runtime','stop'],cwd=ROOT)
            shutil.copytree(ROOT/'build/card',recovery/'v2-cap')
            if saved.exists():raise RuntimeError('RECOVERY_IMAGE_ALREADY_EXISTS')
            active.rename(saved)
            shutil.copytree(candidate/'classes',ROOT/'build/card/classes',dirs_exist_ok=True)
            shutil.copytree(candidate/'releasepass',ROOT/'build/card/releasepass',dirs_exist_ok=True)
            os.environ['RELEASEPASS_BACKUP_RESUME']=state['token']
            try:start_background(create=True)
            finally:os.environ.pop('RELEASEPASS_BACKUP_RESUME',None)
            full.restore_services(state,runtime)
            from scripts.demo_card import main as provision
            with tempfile.TemporaryDirectory(prefix='profile-',dir=recovery) as folder:
                p=Path(folder)/'profile.json'
                p.write_text(json.dumps({'profile':profile|{'job_title':''}}),encoding='utf-8')
                provision(keep_demo_pin=True,profile_file=p)
            current=json.loads((ROOT/'data/demo-card.json').read_text())
            owner=login('approver');admin=login('admin');connected=owner|pairing
            bridge('POST','/connect',headers=connected,body={'reader':current['reader']})
            assert bridge('POST','/verify-pin',headers=connected,body={'pin':current['pin']})['verified']
            assert bridge('GET','/capabilities',headers=connected)['applet_version']==3
            restored=bridge('GET','/profile',headers=connected)['profile']
            assert all(restored[k]==v for k,v in profile.items())
            # A new card starts at zero; its initial demo allowance is a real Admin grant,
            # claimed with the owner's PIN/ECC rather than injected into card storage.
            grant=api('POST',f"/cards/{current['card_id']}/quota-grants",headers=admin|{'Idempotency-Key':'initial-demo-v3-'+current['card_id']},
                      body={'amount':'100','reason':'Initial allowance for V3 ReleasePass demonstration'})
            receipt=bridge('POST','/quota/claim',headers=connected,body={'grant_id':grant['id'],'pin':current['pin']})
            assert receipt['backend_accepted'] and receipt['balance']=='100'
            bridge('POST','/profile/sync',headers=connected)
            report.update(passed=True,new_card_id=current['card_id'],applet_version=3,pin_preserved=current['pin']==demo['pin'],
                profile_preserved=True,initial_quota='100',grant_id=grant['id'],old_public_key_history_preserved=True,
                cap_components_sha256=cap_fingerprint())
        finally:
            if connected:
                try:bridge('POST','/disconnect',headers=connected)
                except Exception:pass
            for token in tokens:
                try:api('POST','/auth/logout',headers=token)
                except Exception:pass
            full.dbbackup.write_json(report_file,report)
    print(json.dumps(report))


if __name__=='__main__':main()
