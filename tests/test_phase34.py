import hashlib
import hmac
import json
import secrets
import time
import uuid

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.cmac import CMAC

from releasepass import protocol as wire
from releasepass.pcsc import checked
from .card_harness import AppletHarness, ROOT, select


PROFILE = {'display_name': 'Nguyễn An', 'employee_code': 'RP001',
           'email': 'an@example.test', 'department': 'Phát hành'}


def provision(transport, profile=PROFILE):
    key = serialization.load_pem_private_key((ROOT / 'data/backend-key.pem').read_bytes(), None)
    ticket = wire.enroll_ticket(str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()), 1, secrets.token_bytes(32))
    encoded = wire.encode_profile(profile)
    packet = wire.envelope(ticket, key.sign(ticket, ec.ECDSA(hashes.SHA256()))) + b'\x06123456'
    packet += len(encoded).to_bytes(2, 'big') + encoded
    proof = checked(transport.transmit(wire.command(0x70, packet)))
    info = wire.decode_info(checked(transport.transmit(wire.command(0x10))))
    return info, proof[:65], key


@pytest.fixture
def secured_card():
    card = AppletHarness()
    try:
        card.connect(card.readers()[0])
        checked(select(card, wire.AID))
        info, point, key = provision(card)
        checked(card.transmit(wire.command(0x20, b'123456')))
        yield card, info, point, key
    finally:
        card.close()


def descriptor(info, **changes):
    value = {name: str(uuid.uuid4()) for name, kind, _ in wire.DECISION_FIELDS if kind == 'uuid'}
    value.update(nonce=secrets.token_hex(32), revision=1, package_name='com.releasepass.capability',
                 version_name='2.0', version_code=2, apk_sha256=hashlib.sha256(b'apk-fixture').hexdigest(),
                 apk_size=8536, apk_certificate_sha256='ab' * 32, card_id=info['card_id'],
                 approver_id=info['user_id'], key_version=info['key_version'],
                 issued_at=int(time.time()), expires_at=int(time.time()) + 1800)
    value.update(changes)
    return wire.encode_descriptor(value)


def sign_packet(raw, key):
    ticket = wire.decision_ticket(raw, int(time.time()) + 300)
    return len(raw).to_bytes(2, 'big') + raw + wire.envelope(ticket, key.sign(ticket, ec.ECDSA(hashes.SHA256())))


def send_sign(card, raw, key):
    return checked(card.transmit(wire.command(0x40, sign_packet(raw, key), extended=True)))


def read_profile(card):
    return wire.decode_profile(checked(card.transmit(wire.command(0x30, extended=True))))


def verify_receipt(raw, point):
    receipt = wire.decode_receipt(raw)
    wire.verify(point, bytes.fromhex(receipt['signature_hex']),
                wire.signing_input(bytes.fromhex(receipt['descriptor_hex']), int(receipt['sign_counter'])))
    return receipt


def test_encrypted_profile_independent_kdf_cmac_and_iv(secured_card):
    card, _, _, _ = secured_card
    assert read_profile(card) == PROFILE
    snapshot = json.loads(card.exchange('DUMP 0'))
    record = bytes.fromhex(snapshot['record'])
    salt = bytes.fromhex(snapshot['salts'])[snapshot['salt_slot'] * 16:][:16]
    base = hashlib.pbkdf2_hmac('sha256', b'123456', salt, wire.KDF_ITERATIONS, 32)
    seed = bytes.fromhex(snapshot['secret'])
    encryption_key = hmac.digest(seed, wire.KDF_ENC_DOMAIN + base, 'sha256')[:16]
    mac_key = hmac.digest(seed, wire.KDF_MAC_DOMAIN + base, 'sha256')[:16]
    length = int.from_bytes(record[24:26], 'big')
    mac = CMAC(algorithms.AES(mac_key))
    mac.update(record[:26 + length])
    mac.verify(record[26 + length:42 + length])
    decrypted = Cipher(algorithms.AES(encryption_key), modes.CBC(record[8:24])).decryptor().update(record[26:26 + length])
    assert decrypted.rstrip(b'\x00').removesuffix(b'\x80') == wire.encode_profile(PROFILE)
    assert PROFILE['display_name'].encode() not in record
    assert b'123456' not in record
    updated = PROFILE | {'display_name': 'Đỗ Bình'}
    checked(card.transmit(wire.command(0x31, wire.encode_profile(updated))))
    newer = bytes.fromhex(json.loads(card.exchange('DUMP 0'))['record'])
    assert newer[8:24] != record[8:24]
    assert int.from_bytes(newer[4:8], 'big') == int.from_bytes(record[4:8], 'big') + 1
    assert read_profile(card) == updated


def test_profile_schema_identity_and_integrity_are_enforced(secured_card):
    card, _, _, _ = secured_card
    altered = wire.encode_profile(PROFILE | {'employee_code': 'ATTACK'})
    assert card.transmit(wire.command(0x31, altered))[-2:] == b'\x6a\x80'
    malformed = wire.encode_profile(PROFILE).replace('Nguyễn An'.encode(), b'\xc0\xaf' + b'a' * (len('Nguyễn An'.encode()) - 2))
    assert card.transmit(wire.command(0x31, malformed))[-2:] == b'\x6a\x80'
    assert card.transmit(wire.command(0x31, wire.encode_profile(PROFILE) + b'\x00'))[-2:] == b'\x6a\x80'
    assert read_profile(card) == PROFILE
    assert card.exchange('TAMPER 0 26') == 'OK'
    response = card.transmit(wire.command(0x30, extended=True))
    assert response == b'\x69\x85'
    checked(card.transmit(wire.command(0x21)))
    assert card.transmit(wire.command(0x30, extended=True)) == b'\x69\x82'
    assert card.transmit(wire.command(0x20, b'123456')) == b'\x69\x85'
    assert not wire.decode_info(checked(card.transmit(wire.command(0x10))))['verified']


def test_signing_binding_fresh_pin_counter_and_idempotent_receipts(secured_card):
    card, info, point, key = secured_card
    raw = descriptor(info)
    packet = sign_packet(raw, key)
    damaged = bytearray(packet)
    damaged[100] ^= 1
    assert card.transmit(wire.command(0x40, damaged, extended=True))[-2:] in (b'\x69\x82', b'\x6a\x80')
    checked(card.transmit(wire.command(0x20, b'123456')))
    saved = send_sign(card, raw, key)
    result = verify_receipt(saved, point)
    assert result['descriptor_hex'] == raw.hex() and result['sign_counter'] == '1'
    assert send_sign(card, raw, key) == saved
    assert checked(card.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == saved
    assert card.transmit(wire.command(0x40, sign_packet(descriptor(info), key), extended=True))[-2:] == b'\x69\x82'
    changed = descriptor(info, challenge_id=result['descriptor']['challenge_id'])
    checked(card.transmit(wire.command(0x20, b'123456')))
    assert card.transmit(wire.command(0x40, sign_packet(changed, key), extended=True))[-2:] == b'\x69\x85'
    checked(card.transmit(wire.command(0x20, b'123456')))
    wrong_identity = descriptor(info, card_id=str(uuid.uuid4()))
    assert card.transmit(wire.command(0x40, sign_packet(wrong_identity, key), extended=True))[-2:] == b'\x69\x82'
    checked(card.transmit(wire.command(0x20, b'123456')))
    second = verify_receipt(send_sign(card, descriptor(info), key), point)
    assert second['sign_counter'] == '2'
    listing = checked(card.transmit(wire.command(0x41, b'\x00\x00\x08')))
    assert listing == b'\x00\x02\x00\x00\x02\x00\x00\x00\x01'


def test_pin_change_reencrypts_profile_and_all_receipts_and_ends_session(secured_card):
    card, info, point, key = secured_card
    saved = send_sign(card, descriptor(info), key)
    before = json.loads(card.exchange('DUMP 1'))
    checked(card.transmit(wire.command(0x22, b'\x06123456\x06654321')))
    assert card.transmit(wire.command(0x30, extended=True)) == b'\x69\x82'
    assert card.transmit(wire.command(0x20, b'123456')) == b'\x63\xc2'
    checked(card.transmit(wire.command(0x20, b'654321')))
    assert read_profile(card) == PROFILE
    assert checked(card.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == saved
    after = json.loads(card.exchange('DUMP 1'))
    assert before['record'] != after['record'] and before['salts'] != after['salts']
    card.disconnect(); card.connect(card.readers()[0]); checked(select(card, wire.AID))
    assert card.transmit(wire.command(0x42, b'\x00\x00', extended=True)) == b'\x69\x82'
    checked(card.transmit(wire.command(0x20, b'654321')))
    assert read_profile(card) == PROFILE
    assert verify_receipt(checked(card.transmit(wire.command(0x42, b'\x00\x00', extended=True))), point)['sign_counter'] == '1'


def test_reset_after_shadow_preparation_keeps_old_pin_and_live_records(secured_card):
    card, info, _, key = secured_card
    saved = send_sign(card, descriptor(info), key)
    assert card.exchange('PREPARE_PIN ' + b'654321'.hex()) == 'OK'
    card.disconnect(); card.connect(card.readers()[0]); checked(select(card, wire.AID))
    checked(card.transmit(wire.command(0x20, b'123456')))
    assert read_profile(card) == PROFILE
    assert checked(card.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == saved


def test_receipt_capacity_refuses_overwrite_and_preserves_counter(secured_card):
    card, info, _, key = secured_card
    first = None
    for index in range(32):
        if index:
            checked(card.transmit(wire.command(0x20, b'123456')))
        receipt = send_sign(card, descriptor(info), key)
        if first is None:
            first = receipt
    checked(card.transmit(wire.command(0x20, b'123456')))
    assert card.transmit(wire.command(0x40, sign_packet(descriptor(info), key), extended=True))[-2:] == b'\x6a\x84'
    assert checked(card.transmit(wire.command(0x42, b'\x00\x00', extended=True))) == first
    information = checked(card.transmit(wire.command(0x13)))
    assert int.from_bytes(information[19:21], 'big') == 32
    assert int.from_bytes(information[27:35], 'big') == 32
