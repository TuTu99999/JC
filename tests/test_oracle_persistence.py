"""Regression tests against the native Oracle VM and its real NVM image."""
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import uuid

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime, ROOT
from releasepass.pcsc import checked

pytestmark = pytest.mark.skipif(
    not (ROOT / 'data/oracle/configured.json').exists(),
    reason='Native Oracle SDK has not been provisioned',
)


def free_port():
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        return server.getsockname()[1]


def select(client, aid=wire.AID):
    checked(client.transmit(bytes.fromhex('00A40400') + bytes([len(aid)]) + aid))


def info(client):
    return wire.decode_info(checked(client.transmit(wire.command(0x10))))


def personalize(client):
    ticket = wire.enroll_ticket(
        str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()), 1, secrets.token_bytes(32),
    )
    backend_key = serialization.load_pem_private_key((ROOT / 'data/backend-key.pem').read_bytes(), None)
    signed = backend_key.sign(ticket, ec.ECDSA(hashes.SHA256()))
    packet = wire.envelope(ticket, signed) + b'\x06123456'
    result = checked(client.transmit(wire.command(0x70, packet)))
    point = result[:65]
    wire.verify(point, result[67:], wire.PROOF_DOMAIN + ticket)
    return point, backend_key


def test_native_oracle_keeps_identity_private_key_and_pin_block_across_restarts(tmp_path):
    runtime = OracleRuntime(tmp_path / 'card', free_port())
    pids = []
    try:
        runtime.start(create=True)
        pids.append(runtime.process.pid)
        with runtime.client() as client:
            select(client)
            point, key = personalize(client)
            identity = info(client)
            assert client.transmit(wire.command(0x20, b'000000')) == b'\x63\xc2'
            select(client, bytes.fromhex('F052454C5041535302'))
            assert checked(client.transmit(wire.command(0x69))) == b'\x00\x01'
        runtime.stop()

        runtime.start()
        pids.append(runtime.process.pid)
        with runtime.client() as client:
            select(client)
            restored = info(client)
            assert restored['card_id'] == identity['card_id']
            assert restored['user_id'] == identity['user_id']
            assert restored['retries'] == 2
            assert not restored['verified']
            assert checked(client.transmit(wire.command(0x11))) == point
            checked(client.transmit(wire.command(0x20, b'123456')))
            ticket = wire.auth_ticket(
                str(uuid.uuid4()), identity['card_id'], identity['user_id'], int(time.time()) + 60,
                secrets.token_bytes(32), secrets.token_bytes(32),
            )
            signed = key.sign(ticket, ec.ECDSA(hashes.SHA256()))
            proof = checked(client.transmit(wire.command(0x23, wire.envelope(ticket, signed))))
            wire.verify(point, proof, wire.AUTH_PROOF_DOMAIN + ticket)
            for remaining in (2, 1, 0):
                assert client.transmit(wire.command(0x20, b'000000')) == (0x63c0 | remaining).to_bytes(2, 'big')
            assert client.transmit(wire.command(0x20, b'123456')) == b'\x69\x83'
            select(client, bytes.fromhex('F052454C5041535302'))
            assert checked(client.transmit(wire.command(0x69))) == b'\x00\x02'
        runtime.stop()

        runtime.start()
        pids.append(runtime.process.pid)
        with runtime.client() as client:
            select(client)
            assert info(client)['card_id'] == identity['card_id']
            assert info(client)['retries'] == 0
            assert checked(client.transmit(wire.command(0x11))) == point
            assert client.transmit(wire.command(0x20, b'123456')) == b'\x69\x83'
            select(client, bytes.fromhex('F052454C5041535302'))
            assert checked(client.transmit(wire.command(0x69))) == b'\x00\x03'
        assert len(set(pids)) == 3
    finally:
        runtime.stop()


def test_native_oracle_wrong_pin_survives_abrupt_process_exit(tmp_path):
    runtime = OracleRuntime(tmp_path / 'card', free_port())
    client = None
    try:
        runtime.start(create=True)
        first_pid = runtime.process.pid
        client = runtime.client()
        select(client)
        point, _ = personalize(client)
        assert client.transmit(wire.command(0x20, b'000000')) == b'\x63\xc2'
        # Simulate an unexpected process loss before disconnect/power-down.
        runtime._terminate_owned()
        with pytest.raises(RuntimeError):
            client.close()
        client = None
        runtime.stop()
        runtime.start()
        assert runtime.process.pid != first_pid
        with runtime.client() as restored:
            select(restored)
            assert info(restored)['retries'] == 2
            assert checked(restored.transmit(wire.command(0x11))) == point
    finally:
        if client:
            try:
                client.close()
            except RuntimeError:
                pass
        runtime.stop()


def test_oracle_rejects_duplicate_owner_changed_cap_and_missing_image(tmp_path):
    directory = tmp_path / 'card'
    runtime = OracleRuntime(directory, free_port())
    try:
        runtime.start(create=True)
        duplicate = OracleRuntime(directory, free_port())
        with pytest.raises(RuntimeError, match='already in use'):
            duplicate.start()
    finally:
        runtime.stop()

    manifest_path = directory / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    changed = manifest | {'cap_components_sha256': '0' * 64}
    manifest_path.write_text(json.dumps(changed))
    original_image = runtime.image.read_bytes()
    with pytest.raises(RuntimeError, match='CAP changed'):
        OracleRuntime(directory, free_port()).start(create=True)
    assert runtime.image.read_bytes() == original_image

    manifest_path.write_text(json.dumps(manifest))
    runtime.image.unlink()
    with pytest.raises(RuntimeError, match='image is missing'):
        OracleRuntime(directory, free_port()).start(create=True)
    assert not runtime.image.exists()


def test_oracle_rejects_truncated_image_without_replacing_it(tmp_path):
    runtime = OracleRuntime(tmp_path / 'card', free_port())
    try:
        runtime.start(create=True)
    finally:
        runtime.stop()
    damaged = b'damaged-test-image'
    runtime.image.write_bytes(damaged)
    with pytest.raises(RuntimeError, match='truncated'):
        runtime.start(create=True)
    assert runtime.image.read_bytes() == damaged


def test_oracle_background_launcher_returns_and_stops_cleanly(tmp_path):
    arguments = [
        sys.executable, '-m', 'releasepass.oracle_runtime',
    ]
    options = ['--data-dir', str(tmp_path / 'card'), '--port', str(free_port())]
    try:
        started = subprocess.run(
            arguments + ['start', '--create'] + options,
            cwd=ROOT, capture_output=True, text=True, timeout=25,
        )
        assert started.returncode == 0, started.stderr
        assert json.loads(started.stdout)['running']
        status = subprocess.run(
            arguments + ['status'] + options,
            cwd=ROOT, capture_output=True, text=True, timeout=5,
        )
        assert status.returncode == 0
        assert json.loads(status.stdout)['running']
    finally:
        stopped = subprocess.run(
            arguments + ['stop'] + options,
            cwd=ROOT, capture_output=True, text=True, timeout=25,
        )
        assert stopped.returncode == 0, stopped.stderr
        assert not json.loads(stopped.stdout)['running']


def test_oracle_console_forwards_native_output_and_runs_until_stopped(tmp_path):
    directory = tmp_path / 'card'
    arguments = [sys.executable, '-m', 'releasepass.oracle_runtime']
    options = ['--data-dir', str(directory), '--port', str(free_port())]
    output_path = tmp_path / 'console.log'
    with output_path.open('wb') as output:
        process = subprocess.Popen(
            arguments + ['start', '--console', '--create'] + options,
            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    try:
        status_path = directory / 'status.json'
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            assert process.poll() is None, output_path.read_text()
            if status_path.exists():
                status = json.loads(status_path.read_text())
                if status.get('running'):
                    break
            time.sleep(0.1)
        else:
            pytest.fail(output_path.read_text())
        assert status['console']
        assert process.poll() is None
        assert 'Oracle Java Card Simulator (v26.0' in output_path.read_text()
    finally:
        stopped = subprocess.run(
            arguments + ['stop'] + options,
            cwd=ROOT, capture_output=True, text=True, timeout=25,
        )
        assert stopped.returncode == 0, stopped.stderr
        assert process.wait(timeout=15) == 0, output_path.read_text()
    assert not json.loads(status_path.read_text())['running']
