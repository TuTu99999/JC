"""Preserve V1 evidence and issue the V2 card without overwriting the old NVM."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from releasepass import protocol as wire
from releasepass.database_crypto import DatabaseCipher,load_secret
from releasepass.pcsc import PCSC,DEFAULT_READER,checked,CardError
from releasepass import full_backup as full
from releasepass.oracle_runtime import start_background


def export_old():
    demo=json.loads((ROOT/'data/demo-card.json').read_text())
    card=None
    try:
        for attempt in range(10):
            card=PCSC()
            try:
                card.connect(DEFAULT_READER)
                break
            except CardError as error:
                card.close();card=None
                if error.code not in ('NO_CARD','CARD_REMOVED','READER_UNAVAILABLE') or attempt==9:raise
                time.sleep(1)
        checked(card.transmit(bytes.fromhex('00A4040009')+wire.AID))
        info=wire.decode_info(checked(card.transmit(wire.command(0x10))))
        storage=checked(card.transmit(wire.command(0x13)))
        if info['card_id']!=demo['card_id'] or storage[3:19].hex()!=demo.get('salt_hex'):
            raise RuntimeError('CURRENT_DEMO_PIN_METADATA_MISMATCH')
        checked(card.transmit(wire.command(0x20,demo['pin'].encode('ascii'))))
        profile=wire.decode_profile(checked(card.transmit(wire.command(0x30,extended=True))))
        count=int.from_bytes(storage[19:21],'big')
        raws=[checked(card.transmit(wire.command(0x42,i.to_bytes(2,'big'),extended=True))) for i in range(count)]
        result={'info':info,'profile':profile,'receipts_hex':[value.hex() for value in raws]}
        config=json.loads((ROOT/'data/database.json').read_text())
        cipher=DatabaseCipher(load_secret(config['encryption_key']),config['schema'])
        recovery=ROOT/'data/card-controls-recovery'
        recovery.mkdir(exist_ok=True)
        (recovery/'old-card-export.aesgcm').write_bytes(cipher.encrypt('backup','card-export',(info['card_id'],),json.dumps(result).encode()))
        shutil.copyfile(ROOT/'data/demo-card.json',recovery/'old-demo-card.json')
        return result
    finally:
        if card:card.close()


def main():
    report={'passed':False}
    candidate=ROOT/'build/card-controls-v2'
    if not (candidate/'releasepass/card/javacard/card.cap').exists():
        raise RuntimeError('BUILD_V2_CAP_FIRST')
    start_background(create=False)
    exported=export_old()
    report['old_card_id']=exported['info']['card_id']
    # Full backup restarts the APIs with the new schema/routes, while retaining V1 CAP/NVM.
    snapshot=full.run(reason='pre-card-controls-upgrade')
    report['pre_upgrade_backup']=snapshot['files']
    exported=export_old()
    full.start_service('backend','')
    full.start_service('bridge','')
    credentials=json.loads((ROOT/'data/demo-credentials.json').read_text())
    token=None
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=60) as api:
        account=credentials['accounts']['approver']
        login=api.post('/auth/login',json={'username':'approver','password':account['password']})
        login.raise_for_status();token=login.json()['access_token']
        try:
            response=api.post(f"/cards/{exported['info']['card_id']}/receipt-archives",
                              headers={'Authorization':'Bearer '+token},json={'receipts_hex':exported['receipts_hex']})
            if exported['receipts_hex']:
                response.raise_for_status()
                report['historical_receipts_archived']=response.json()['archived']
            else:report['historical_receipts_archived']=0
        finally:
            api.post('/auth/logout',headers={'Authorization':'Bearer '+token})
    configuration=json.loads((ROOT/'data/database.json').read_text())
    runtime=json.loads(Path(configuration['runtime']).read_text())
    state={'owner_pid':os.getpid(),'token':os.urandom(32).hex(),'postgres':True,
           'backend':True,'bridge':True,'oracle':True}
    full.dbbackup.write_json(ROOT/'data/full-backup-maintenance.json',state)
    saved=ROOT/'data'/time.strftime('oracle-card-pre-controls-%Y%m%d-%H%M%S')
    source=ROOT/'data/oracle-card'
    # Both sides of the rename stay under the explicitly named project data directory.
    if source.resolve().parent!=(ROOT/'data').resolve() or saved.resolve().parent!=(ROOT/'data').resolve() or saved.exists():
        raise RuntimeError('CARD_MIGRATION_PATH_INVALID')
    recovery=ROOT/'data/card-controls-recovery'
    try:
        full.stop_service('bridge');full.stop_service('backend')
        full.command([sys.executable,'-E','-m','releasepass.oracle_runtime','stop'],cwd=ROOT)
        shutil.copytree(ROOT/'build/card',recovery/'old-cap',dirs_exist_ok=True)
        source.rename(saved)
        shutil.copytree(candidate/'classes',ROOT/'build/card/classes',dirs_exist_ok=True)
        shutil.copytree(candidate/'releasepass',ROOT/'build/card/releasepass',dirs_exist_ok=True)
        os.environ['RELEASEPASS_BACKUP_RESUME']=state['token']
        start_background(create=True)
        full.restore_services(state,runtime)
    except BaseException:
        # Preserve every image. The previous image is never deleted or rewritten.
        report['old_image']=str(saved)
        full.dbbackup.write_json(ROOT/'build/reports/card-controls-upgrade.json',report)
        raise
    finally:
        os.environ.pop('RELEASEPASS_BACKUP_RESUME',None)
    from scripts.demo_card import main as provision
    # Profile export contains personal data; restrict the temporary file directory.
    with tempfile.TemporaryDirectory(prefix='profile-',dir=recovery) as directory:
        private=Path(directory)
        username=full.command(['whoami.exe']).decode().strip()
        full.command(['icacls.exe',private,'/inheritance:r','/grant:r',username+':(OI)(CI)F','SYSTEM:(OI)(CI)F'])
        profile_file=private/'profile.json'
        profile_file.write_text(json.dumps({'profile':exported['profile']}),encoding='utf-8')
        provision(keep_demo_pin=True,profile_file=profile_file)
    report.update(passed=True,old_image=str(saved),new_card_id=json.loads((ROOT/'data/demo-card.json').read_text())['card_id'],
                  profile_preserved=True,pin_preserved=True,old_public_keys_preserved=True)
    full.dbbackup.write_json(ROOT/'build/reports/card-controls-upgrade.json',report)
    print(json.dumps(report))


if __name__=='__main__':main()
