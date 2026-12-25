"""Functional inspection through a test-only host; never adds a key-export APDU."""
import hashlib
import hmac
import json
import os

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.cmac import CMAC

from releasepass import protocol as wire

from .card_harness import ROOT, AppletHarness, select
from .test_card_v3 import CardPort, png


@pytest.fixture(autouse=True)
def candidate_build(monkeypatch):
    if not os.environ.get('RELEASEPASS_TEST_CARD_BUILD'):
        build = ROOT / 'build/card-envelope-pin-salt'
        if not (build / 'classes').exists():
            pytest.skip('Build card-envelope before running envelope tests')
        monkeypatch.setenv('RELEASEPASS_TEST_CARD_BUILD', str(build))


def snapshot(harness, record=0):
    return json.loads(harness.exchange(f'DUMP {record}'))


def open_test_envelope(view, pin):
    """Independent functional check on synthetic test keys, not a production interface."""
    side = view['salt_slot']
    salt = bytes.fromhex(view['salts'])[side * 16:side * 16 + 16]
    seed = bytes.fromhex(view['secret'])
    material = hashlib.pbkdf2_hmac('sha256', pin, salt, 10000, 32)
    if view.get('key_model') == 3:
        kek, auth = material[:16], material[16:]
    else:
        kek = hmac.digest(seed, b'RP/PIN-KEK-ENC/v1\0' + material, 'sha256')[:16]
        auth = hmac.digest(seed, b'RP/PIN-KEK-MAC/v1\0' + material, 'sha256')[:16]
    capsule = bytes.fromhex(view['pin_capsules'])[side * 64:side * 64 + 64]
    tag = CMAC(algorithms.AES(auth))
    tag.update(capsule[:48])
    tag.verify(capsule[48:])
    decoder = Cipher(algorithms.AES(kek), modes.CBC(capsule[:16])).decryptor()
    keys = decoder.update(capsule[16:48]) + decoder.finalize()
    assert keys[:16] != kek
    return keys


def test_random_data_keys_stay_identical_when_pin_changes_and_ram_is_cleared():
    harness = AppletHarness(auto_authorize=False)
    try:
        harness.connect(harness.readers()[0])
        select(harness, wire.AID)
        card = CardPort(harness).provision()
        assert card.call(0x16)[12] == 3
        card.photo(png(1500))
        card.claim(5)
        card.sign()
        card.pin()
        before = snapshot(harness)
        original_keys = open_test_envelope(before, b'123456')
        assert open_test_envelope({**before, 'secret': '00' * 32}, b'123456') == original_keys
        records = {i: snapshot(harness, i)['record'] for i in (0, 1, 33, 34, 35, 36)}
        point = card.call(0x11)
        assert json.loads(harness.exchange('KEY_STATE'))['enc']
        card.call(0x22, b'\x06123456\x06654321')
        cleared = json.loads(harness.exchange('KEY_STATE'))
        assert cleared['workspace_transient']
        assert not any(cleared[name] for name in ('enc', 'mac', 'wrapEnc', 'wrapMac'))
        after = snapshot(harness)
        assert open_test_envelope(after, b'654321') == original_keys
        assert before['pin_capsules'] != after['pin_capsules']
        assert before['salts'] != after['salts']
        assert {i: snapshot(harness, i)['record'] for i in records} == records
        card.pin(b'654321')
        assert card.call(0x11) == point
        card.call(0x21)
        assert not json.loads(harness.exchange('KEY_STATE'))['enc']
        card.pin(b'654321')
        harness.disconnect()
        harness.connect(harness.readers()[0])
        select(harness, wire.AID)
        assert not json.loads(harness.exchange('KEY_STATE'))['enc']
        card.pin(b'654321')
        assert open_test_envelope(snapshot(harness), b'654321') == original_keys
    finally:
        harness.close()


def test_modified_envelope_fails_closed_and_does_not_leave_unlocked_keys():
    harness = AppletHarness(auto_authorize=False)
    try:
        harness.connect(harness.readers()[0])
        select(harness, wire.AID)
        card = CardPort(harness).provision()
        view = snapshot(harness)
        position = view['salt_slot'] * 64 + 16
        assert harness.exchange(f'TAMPER_CAPSULE {position}') == 'OK'
        assert card.call(0x20, b'123456', ok=False)[-2:] != b'\x90\x00'
        state = json.loads(harness.exchange('KEY_STATE'))
        assert not any(state[name] for name in ('enc', 'mac', 'wrapEnc', 'wrapMac'))
        harness.exchange(f'TAMPER_CAPSULE {position}')
        card.pin()
        assert open_test_envelope(snapshot(harness), b'123456')
    finally:
        harness.close()
