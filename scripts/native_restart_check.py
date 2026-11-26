"""Separate Terminate/restart evidence from reset evidence on a diagnostic card."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from releasepass.pcsc import PCSC,checked
from releasepass import protocol as wire


def cap_fingerprint():
    # ZIP timestamps change on rebuild. Compare actual CAP component contents.
    path=ROOT/'card/bin/Debug/releasepass/card/javacard/card.cap'
    digest=hashlib.sha256()
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            if name.endswith('.cap'):
                data=archive.read(name)
                digest.update(name.encode('utf-8')+b'\x00'+len(data).to_bytes(4,'big')+data)
    return digest.hexdigest()


def process_identity():
    result=subprocess.run(['powershell.exe','-NoProfile','-Command',
        "Get-Process -Name jcvm_Default -ErrorAction SilentlyContinue | ForEach-Object { '{0}:{1}' -f $_.Id,$_.StartTime.ToUniversalTime().ToString('o') }"],
        capture_output=True,text=True,check=True)
    return result.stdout.strip()


def run(mode):
    baseline_path=ROOT/'build/reports/native-restart-before.json'
    report={'mode':mode,'transport':'windows-pcsc','checks':[],'passed':False}
    card=PCSC()
    try:
        def connect(aid):
            card.connect('JAVACOS Virtual Contact Reader 0')
            checked(card.transmit(bytes.fromhex('00A40400')+bytes([len(aid)])+aid))
        def info():return wire.decode_info(checked(card.transmit(wire.command(0x10))))
        connect(wire.AID)
        current=info()
        report['info']=current
        report['jcvm_process']=process_identity()
        report['cap_components_sha256']=cap_fingerprint()
        if mode=='prepare':
            checkpoint=json.loads((ROOT/'data/native-flow-checkpoint.json').read_text())
            if current['card_id']!=checkpoint['card_id']:
                raise RuntimeError('Only the dedicated native-flow diagnostic card may be PIN-blocked.')
            pin=checkpoint['pin']
            wrong=str((int(pin[0])+1)%10)+pin[1:]
            # This test card has already been revoked by native_flow.py.
            # Check each retry across reset, then verify even the correct PIN is blocked.
            for remaining in range(current['retries']-1,-1,-1):
                response=card.transmit(wire.command(0x20,wrong.encode('ascii')))
                assert response[-2:]==(0x63c0|remaining).to_bytes(2,'big')
                card.disconnect();connect(wire.AID)
                assert info()['retries']==remaining
            assert card.transmit(wire.command(0x20,pin.encode('ascii')))[-2:]==b'\x69\x83'
            report['checks'].append({'name':'pin_blocks_after_three_errors_and_survives_reset','passed':True})
            report['info']=info()
            point=checked(card.transmit(wire.command(0x11)))
            assert point.hex()==checkpoint['public_key_hex']
            report['public_key_sha256']=hashlib.sha256(point).hexdigest()
            connect(bytes.fromhex('F052454C5041535302'))
            report['counter']=int.from_bytes(checked(card.transmit(wire.command(0x69))),'big')
            report['passed']=True
        else:
            baseline=json.loads(baseline_path.read_text())
            assert baseline['passed']
            same_cap=report['cap_components_sha256']==baseline['cap_components_sha256']
            report['checks'].append({'name':'same_cap_components_before_and_after','passed':same_cap})
            report['checks'].append({'name':'jcvm_process_restarted',
                'passed':bool(report['jcvm_process']) and report['jcvm_process']!=baseline['jcvm_process']})
            same_identity=current['personalized'] and all(current[k]==baseline['info'][k]
                for k in ('card_id','user_id','key_version','retries'))
            report['checks'].append({'name':'identity_and_pin_block_persisted','passed':same_identity})
            if current['personalized']:
                point=checked(card.transmit(wire.command(0x11)))
                report['public_key_sha256']=hashlib.sha256(point).hexdigest()
                report['checks'].append({'name':'public_key_persisted',
                    'passed':report['public_key_sha256']==baseline['public_key_sha256']})
                if same_identity:
                    pin=json.loads((ROOT/'data/native-flow-checkpoint.json').read_text())['pin']
                    report['checks'].append({'name':'correct_pin_still_blocked',
                        'passed':card.transmit(wire.command(0x20,pin.encode('ascii')))[-2:]==b'\x69\x83'})
            connect(bytes.fromhex('F052454C5041535302'))
            report['counter']=int.from_bytes(checked(card.transmit(wire.command(0x69))),'big')
            report['checks'].append({'name':'persistent_counter_survived_restart',
                'passed':report['counter']==baseline['counter']+1})
            report['passed']=all(row['passed'] for row in report['checks'])
            if not same_cap:
                report['error']='Inconclusive: CAP components changed. Repeat with identical applet artifacts before judging restart persistence.'
            elif not report['passed']:
                report['error']='Restart persistence gate failed; inspect checks and do not treat reset as restart.'
    except Exception as error:
        report['error']=str(error)
    finally:card.close()
    destination=baseline_path if mode=='prepare' else ROOT/'build/reports/native-restart-after.json'
    destination.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    return report['passed']


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['prepare','check'])
    sys.exit(0 if run(parser.parse_args().mode) else 1)
