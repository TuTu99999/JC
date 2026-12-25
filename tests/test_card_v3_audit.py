"""Regression cases found by tracing V3 state transitions, not just happy paths."""
import hashlib
import os
import secrets
import uuid
from contextlib import contextmanager

import pytest

from releasepass import protocol as wire, card_v3 as v3
from releasepass.pcsc import checked, CardError
from .card_harness import AppletHarness, ROOT, select
from .test_card_v3 import card, CardPort, png


@contextmanager
def short_response(card, ins):
    original=card.transport.transmit
    def transmit(packet):
        if packet[:2]==bytes([0x80,ins]):
            assert packet[4]==0 and packet[-2:]==b'\x10\x00'
            packet=packet[:-2]+b'\x00\x01'
        return original(packet)
    card.transport.transmit=transmit
    try:yield
    finally:card.transport.transmit=original


def test_short_le_claim_does_not_credit_or_consume_counter(card):
    packet,ticket=card.make_claim(3)
    before=card.state()
    with short_response(card,0x52):
        assert card.call(0x52,packet,ok=False)==b'\x67\x00'
    assert card.state()==before
    assert int.from_bytes(card.call(0x13)[19:21],'big')==0


def test_short_le_decision_does_not_spend_or_append_receipt(card):
    card.claim(3);card.pin()
    packet=card.packet(card.decision());before=card.state()
    with short_response(card,0x40):
        assert card.call(0x40,packet,ok=False)==b'\x67\x00'
    assert card.state()==before
    assert int.from_bytes(card.call(0x13)[19:21],'big')==1


def rotation_packet(card,new_version):
    ticket=wire.rotation_ticket(str(uuid.uuid4()),card.info['card_id'],card.info['user_id'],
                                card.info['key_version'],new_version,card.point,secrets.token_bytes(32))
    return ticket,card.sign_envelope(ticket)


def test_short_le_rotation_does_not_switch_key(card):
    old=card.call(0x11);card.pin()
    ticket,packet=rotation_packet(card,2)
    with short_response(card,0x71):
        assert card.call(0x71,packet,ok=False)==b'\x67\x00'
    assert card.call(0x11)==old
    assert wire.decode_info(card.call(0x10))['key_version']==1


def test_short_le_personalize_leaves_card_blank_and_retryable(monkeypatch):
    if not os.environ.get('RELEASEPASS_TEST_CARD_BUILD'):
        monkeypatch.setenv('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card-v3'))
    transport=AppletHarness(auto_authorize=False)
    try:
        transport.connect(transport.readers()[0]);checked(select(transport,wire.AID))
        port=CardPort(transport)
        with short_response(port,0x70):
            with pytest.raises(CardError):port.provision()
        assert not wire.decode_info(port.call(0x10))['personalized']
        port.provision()
        assert port.state()==(0,0,0)
    finally:transport.close()


def test_short_le_photo_begin_preserves_existing_upload(card):
    image=png(1000)
    begin=len(image).to_bytes(2,'big')+b'\x02'+hashlib.sha256(image).digest()
    upload=card.call(0x61,begin)
    with short_response(card,0x61):
        assert card.call(0x61,begin,ok=False)==b'\x67\x00'
    card.call(0x62,upload+b'\0\0'+image)
    card.call(0x63,upload)
    assert card.read_photo()==image


@pytest.mark.parametrize('ins',[0x10,0x11,0x12,0x13,0x14,0x15,0x16,0x21,0x30,0x72,0x75])
def test_bodyless_commands_reject_unexpected_payload(card,ins):
    assert card.call(ins,b'unexpected',ok=False)[-2:] in (b'\x67\x00',b'\x6a\x80')


def test_authenticated_malformed_commands_never_mutate_committed_records(card):
    import random
    rng=random.Random(20261126)
    card.claim(2);photo=png(1000);card.photo(photo)
    profile=card.call(0x30);state=card.state()
    sizes=(0,1,2,3,4,16,35,47,120,172,256,512,640,900,1000,1104)
    for i in range(200):
        ins=rng.choice((0x31,0x40,0x43,0x52,0x61,0x62,0x63,0x64,0x65))
        data=rng.randbytes(sizes[i%len(sizes)])
        response=card.call(ins,data,ok=False)
        assert response[-2:]!=b'\x6f\x00',(hex(ins),len(data))
    assert card.state()==state and card.call(0x30)==profile
    assert card.read_photo()==photo
    assert int.from_bytes(card.call(0x13)[19:21],'big')==1
