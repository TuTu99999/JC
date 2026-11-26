"""Persistence and exact PIN-rotation power-cut points on the native Oracle VM."""
import concurrent.futures
import shutil
import socket
import time

import pytest

from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime, ROOT
from releasepass.pcsc import checked
from scripts.build_card import build
from .test_phase34 import PROFILE, descriptor, provision, read_profile, send_sign, verify_receipt

pytestmark = pytest.mark.skipif(
    not (ROOT / 'data/oracle/configured.json').exists(), reason='Oracle SDK has not been configured',
)


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def select(client):
    checked(client.transmit(bytes.fromhex('00A4040009') + wire.AID))
    from .card_harness import authorize_transport
    authorize_transport(client)


def test_native_encrypted_profile_receipt_pin_rotation_and_restart(tmp_path):
    runtime = OracleRuntime(tmp_path / 'card', free_port())
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            select(client)
            info, point, key = provision(client)
            started = time.perf_counter()
            checked(client.transmit(wire.command(0x20, b'123456')))
            assert time.perf_counter() - started < 2
            saved = send_sign(client, descriptor(info), key)
            verify_receipt(saved, point)
            checked(client.transmit(wire.command(0x22, b'\x06123456\x06654321')))
        runtime.stop()
        assert PROFILE['display_name'].encode('utf-8') not in runtime.image.read_bytes()
        runtime.start()
        with runtime.client() as client:
            select(client)
            assert client.transmit(wire.command(0x20, b'123456')) == b'\x63\xc2'
            checked(client.transmit(wire.command(0x20, b'654321')))
            assert read_profile(client) == PROFILE
            assert checked(client.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == saved
            assert checked(client.transmit(wire.command(0x11))) == point
            restored = wire.decode_info(checked(client.transmit(wire.command(0x10))))
            assert restored['card_id'] == info['card_id'] and restored['retries'] == 3
    finally:
        runtime.stop()


def test_native_full_receipt_capacity_rotates_all_records_atomically(tmp_path):
    from .test_phase34 import sign_packet
    runtime = OracleRuntime(tmp_path / 'full-card', free_port())
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            select(client)
            info, point, key = provision(client)
            receipts = []
            for index in range(32):
                checked(client.transmit(wire.command(0x20, b'123456')))
                receipts.append(send_sign(client, descriptor(info), key))
            checked(client.transmit(wire.command(0x20, b'123456')))
            assert client.transmit(wire.command(0x40, sign_packet(descriptor(info), key), extended=True)) == b'\x6a\x84'
            checked(client.transmit(wire.command(0x22, b'\x06123456\x06654321')))
        runtime.stop()
        runtime.start()
        with runtime.client() as client:
            select(client)
            checked(client.transmit(wire.command(0x20, b'654321')))
            assert read_profile(client) == PROFILE
            for index, saved in enumerate(receipts):
                assert checked(client.transmit(wire.command(0x42, index.to_bytes(2, 'big'), extended=True))) == saved
            assert int.from_bytes(checked(client.transmit(wire.command(0x13)))[27:35], 'big') == 32
    finally:
        runtime.stop()


@pytest.mark.parametrize('stage,new_pin_active', [
    ('PIN_CHANGE_BEFORE_PREPARE', False),
    ('PIN_CHANGE_AFTER_PIN_UPDATE', False),
    ('PIN_CHANGE_BEFORE_COMMIT', False),
    ('PIN_CHANGE_AFTER_COMMIT', True),
])
def test_native_power_cut_at_pin_change_transaction_points(tmp_path, stage, new_pin_active):
    sources = tmp_path / 'src'
    shutil.copytree(ROOT / 'card/legacy-v2/src', sources)
    source = sources / 'releasepass/card/ReleasePassApplet.java'
    original = source.read_text(encoding='utf-8')
    marker = '// ' + stage
    assert original.count(marker) == 1
    # Only this isolated test CAP pauses at the selected boundary. The production
    # CAP has comments at these points and exposes no fault injection command.
    source.write_text(original.replace(marker, marker + '\n            while(scratch[2303] == 0) {}'), encoding='utf-8')
    cap = build(output_dir=tmp_path / 'build', source_dir=sources)
    runtime = OracleRuntime(tmp_path / 'card', free_port(), cap_path=cap)
    client = None
    try:
        runtime.start(create=True)
        with runtime.client() as initial:
            select(initial)
            info, point, key = provision(initial)
            checked(initial.transmit(wire.command(0x20, b'123456')))
            saved = send_sign(initial, descriptor(info), key)
        client = runtime.client()
        select(client)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            operation = executor.submit(client.transmit, wire.command(0x22, b'\x06123456\x06654321'))
            time.sleep(3)
            assert not operation.done(), 'Fault CAP did not pause at its transaction boundary'
            runtime._terminate_owned()
            with pytest.raises(RuntimeError):
                operation.result(timeout=25)
        try:
            client.close()
        except RuntimeError:
            pass
        client = None
        runtime.stop()
        runtime.start()
        with runtime.client() as restored:
            select(restored)
            expected = b'654321' if new_pin_active else b'123456'
            checked(restored.transmit(wire.command(0x20, expected)))
            assert read_profile(restored) == PROFILE
            assert checked(restored.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == saved
            assert checked(restored.transmit(wire.command(0x11))) == point
            assert wire.decode_info(checked(restored.transmit(wire.command(0x10))))['card_id'] == info['card_id']
    finally:
        if client:
            try:
                client.close()
            except (RuntimeError, OSError):
                pass
        runtime.stop()
