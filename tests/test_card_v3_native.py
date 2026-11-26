"""V3 CAP on native Oracle; all images are separate from the demo card."""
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


def test_native_v3_quota_photo_pin_archive_and_restart(tmp_path):
    build=Path(os.environ.get('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card-v3')))
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=build/'releasepass/card/javacard/card.cap')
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
