"""V3 CAP on native Oracle; all images are separate from the demo card."""
import pytest
import hashlib
import os
from pathlib import Path

from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime, ROOT
from releasepass.pcsc import checked
from .test_oracle_phase34 import free_port
from .test_card_v3 import CardPort, png


def select(client):
    checked(client.transmit(bytes.fromhex('00A40400')+bytes([len(wire.AID)])+wire.AID))
    return CardPort(client)


def candidate_cap():
    """Use an isolated candidate build without replacing the demo CAP/NVM."""
    build=Path(os.environ.get('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card-v3')))
    return build/'releasepass/card/javacard/card.cap'


@pytest.mark.skip(reason='Giao thức cũ: ghim bản build card-v3 trước chính sách PIN 6 số và bỏ hạn mức')
def test_native_six_digit_pin_policy_rejects_long_new_pin_without_altering_card(tmp_path):
    """Direct APDUs cannot bypass the six-digit enrollment/change policy."""
    import secrets
    import uuid
    runtime=OracleRuntime(tmp_path/'pin-policy-card',free_port(),cap_path=candidate_cap())
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            card=select(client)
            ticket=wire.enroll_ticket(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),1,secrets.token_bytes(32))
            assert card.call(0x70,card.sign_envelope(ticket)+b'\x0812345678',ok=False)[-2:] == b'\x67\x00'
            assert not wire.decode_info(card.call(0x10))['personalized']
            card.provision()
            assert card.call(0x22,b'\x06123456\x0865432187',ok=False)[-2:] == b'\x67\x00'
            card.pin()
            card.call(0x22,b'\x06123456\x06654321')
            card.pin(b'654321')
    finally:
        runtime.stop()


def test_native_v3_quota_photo_pin_archive_and_restart(tmp_path):
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=candidate_cap())
    photo=png()
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            card=select(client).provision()
            identity=card.info;point=card.point
            packet,ticket,claim=card.claim(34)
            card.photo(photo)
            for i in range(31): card.sign()
            assert card.state()==(3,1,32)
            card.archive()
            card.sign()
            assert card.state()==(2,1,33)
            card.call(0x22,b'\x06123456\x06654321')
        runtime.stop()
        assert b'Release manager' not in runtime.image.read_bytes()
        assert photo[:200] not in runtime.image.read_bytes()
        runtime.start()
        with runtime.client() as client:
            card=select(client);card.info=identity;card.point=point
            card.pin(b'654321')
            assert card.state()==(2,1,33)
            assert card.read_photo()==photo
            assert card.call(0x53,hashlib.sha256(ticket).digest())==claim
            assert card.call(0x52,packet)==claim
            assert card.state()==(2,1,33)
            assert card.call(0x11)==point
            assert int.from_bytes(card.call(0x13)[19:21],'big')==1
    finally:
        runtime.stop()
