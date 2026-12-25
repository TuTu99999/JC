import pytest
import time
import uuid
from releasepass import protocol as wire
from tests.test_card_v3 import CardPort, png
from tests.card_harness import AppletHarness, select

D=b'RP/PIN-RESET/v1\0'
REQUEST=b'RP/PIN-RESET-REQUEST/v1\0'
PROOF=b'RP/PIN-RESET-PROOF/v1\0'

def ticket(card, response):
    info=card.info
    identity=info['key_version'].to_bytes(2,'big')+uuid.UUID(info['card_id']).bytes+uuid.UUID(info['user_id']).bytes
    wire.verify(card.point,response[69:],REQUEST+identity+response[:68])
    now=int(time.time())
    return D+identity[2:]+identity[:2]+response[64:68]+now.to_bytes(8,'big')+(now+60).to_bytes(8,'big')+response[:64]

@pytest.mark.skip(reason='Giao thức cũ: Admin đặt PIN (pin-reset) đã thay bằng khôi phục do chủ thẻ tự đặt PIN')
def test_recovery_preserves_same_card_records_and_rejects_replay():
    h=AppletHarness(auto_authorize=False)
    try:
        h.connect(h.readers()[0]);select(h,wire.AID);card=CardPort(h).provision()
        assert card.call(0x16)[11]==1
        profile=card.call(0x30);card.claim(7);card.photo(png());card.sign()
        state=card.state();receipt=card.call(0x42,b'\0\0');point=card.call(0x11)
        for remaining in (2,1,0): assert card.call(0x20,b'999999',ok=False)[-2:]==bytes([0x63,0xc0|remaining])
        assert card.call(0x20,b'123456',ok=False)[-2:]==b'\x69\x83'
        req=card.call(0x77,b'654321');t=ticket(card,req);packet=card.sign_envelope(t)
        bad=bytearray(packet);bad[-1]^=1
        assert card.call(0x78,bytes(bad),ok=False)[-2:]!=b'\x90\x00'
        proof=card.call(0x78,packet);assert int.from_bytes(proof[:4],'big')==1
        wire.verify(point,proof[5:],PROOF+t+proof[:4])
        repeat=card.call(0x78,packet);assert repeat[:4]==proof[:4]
        card.pin(b'654321');assert card.call(0x30)==profile;assert card.state()==state;assert card.call(0x42,b'\0\0')==receipt;assert card.call(0x11)==point
        assert card.call(0x77,b'654321',ok=False)[-2:]==b'\x6a\x89'
        assert card.call(0x77,b'123456',ok=False)[-2:]==b'\x6a\x89'
        req=card.call(0x77,b'234567');packet2=card.sign_envelope(ticket(card,req));card.call(0x78,packet2)
        assert card.call(0x78,packet,ok=False)[-2:]!=b'\x90\x00'
        card.pin(b'234567');assert card.call(0x30)==profile;assert card.state()==state
        card.call(0x22,b'\x06234567\x06345678');card.pin(b'345678');assert card.call(0x30)==profile
        req=card.call(0x77,b'456789');card.call(0x78,card.sign_envelope(ticket(card,req)));card.pin(b'456789');assert card.call(0x30)==profile
    finally: h.close()


@pytest.mark.skip(reason='Giao thức cũ: Admin đặt PIN (pin-reset) đã thay bằng khôi phục do chủ thẻ tự đặt PIN')
def test_recovery_cancels_pending_nonce_on_deselect_and_binds_each_request():
    h=AppletHarness(auto_authorize=False)
    try:
        h.connect(h.readers()[0]);select(h,wire.AID);card=CardPort(h).provision()
        first=card.sign_envelope(ticket(card,card.call(0x77,b'654321')))
        card.call(0x77,b'234567')
        assert card.call(0x78,first,ok=False)[-2:]!=b'\x90\x00'
        # A previous request cannot reset a fresh session even if the ticket is valid.
        fresh=card.sign_envelope(ticket(card,card.call(0x77,b'345678')))
        h.disconnect();h.connect(h.readers()[0]);select(h,wire.AID)
        assert card.call(0x78,fresh,ok=False)[-2:]!=b'\x90\x00'
        card.pin();assert card.call(0x14)==b'\0'*4
    finally:h.close()
