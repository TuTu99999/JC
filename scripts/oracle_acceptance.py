"""Run live API and PC/SC restart checks on an isolated Oracle test card.

The default Oracle runtime must be stopped first so port 9025 is available.
The backend and bridge remain running. This script owns only its test VM.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import uuid

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime, cap_fingerprint
from releasepass.pcsc import DEFAULT_READER, PCSC, checked


def connect():
    card = PCSC()
    try:
        card.connect(DEFAULT_READER)
        checked(card.transmit(bytes.fromhex('00A4040009F052454C5041535301')))
        return card
    except BaseException:
        card.close()
        raise


def info(card):
    return wire.decode_info(checked(card.transmit(wire.command(0x10))))


def counter(card):
    checked(card.transmit(bytes.fromhex('00A4040009F052454C5041535302')))
    return int.from_bytes(checked(card.transmit(wire.command(0x69))), 'big')


def main():
    directory = ROOT / 'data/fixtures' / ('oracle-flow-' + uuid.uuid4().hex[:8])
    runtime = OracleRuntime(directory, 9025)
    report = {
        'provider': 'Oracle JCDK Simulator 26.0',
        'transport': 'Windows PC/SC',
        'reader': DEFAULT_READER,
        'checks': [],
        'passed': False,
        'vm_pids': [],
    }
    try:
        with httpx.Client(timeout=5, trust_env=False) as client:
            for port in (8000, 8765):
                response = client.get(f'http://127.0.0.1:{port}/health')
                response.raise_for_status()
                assert not response.json()['deployment_enabled']

        runtime.start(create=True)
        report['vm_pids'].append(runtime.process.pid)
        flow = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/native_flow.py')],
            capture_output=True, text=True, timeout=30,
        )
        if flow.returncode:
            raise RuntimeError('Native flow failed. ' + flow.stdout[-2000:])
        report['checks'].append({'name': 'live_backend_bridge_enroll_pin_auth_revoke', 'passed': True})

        checkpoint = json.loads((ROOT / 'data/native-flow-checkpoint.json').read_text())
        pin = checkpoint['pin']
        wrong_pin = str((int(pin[0]) + 1) % 10) + pin[1:]
        card = connect()
        try:
            before = info(card)
            point = checked(card.transmit(wire.command(0x11)))
            assert before['card_id'] == checkpoint['card_id']
            assert card.transmit(wire.command(0x20, wrong_pin.encode())) == b'\x63\xc2'
            first_counter = counter(card)
        finally:
            card.close()

        runtime.stop()
        runtime.start()
        report['vm_pids'].append(runtime.process.pid)
        card = connect()
        try:
            restored = info(card)
            assert restored['card_id'] == before['card_id']
            assert restored['retries'] == 2
            assert checked(card.transmit(wire.command(0x11))) == point
            checked(card.transmit(wire.command(0x20, pin.encode())))
            for remaining in (2, 1, 0):
                assert card.transmit(wire.command(0x20, wrong_pin.encode())) == (0x63c0 | remaining).to_bytes(2, 'big')
            assert card.transmit(wire.command(0x20, pin.encode())) == b'\x69\x83'
            assert counter(card) == first_counter + 1
        finally:
            card.close()
        report['checks'].append({'name': 'identity_public_key_retry_counter_survive_first_restart', 'passed': True})

        runtime.stop()
        runtime.start()
        report['vm_pids'].append(runtime.process.pid)
        card = connect()
        try:
            locked = info(card)
            assert locked['card_id'] == before['card_id']
            assert locked['retries'] == 0
            assert checked(card.transmit(wire.command(0x11))) == point
            assert card.transmit(wire.command(0x20, pin.encode())) == b'\x69\x83'
            assert counter(card) == first_counter + 2
        finally:
            card.close()
        assert len(set(report['vm_pids'])) == 3
        report['checks'].append({'name': 'pin_block_and_counter_survive_second_restart', 'passed': True})
        report['cap_components_sha256'] = cap_fingerprint()
        report['public_key_sha256'] = hashlib.sha256(point).hexdigest()
        report['passed'] = True
    except Exception as error:
        report['error'] = str(error)
    finally:
        runtime.stop()

    (ROOT / 'build/reports/oracle-live-persistence.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return report['passed']


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
