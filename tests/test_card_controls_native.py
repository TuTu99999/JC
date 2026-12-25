"""V2 native Oracle persistence, archive and local revocation without touching demo NVM."""
import pytest
import os
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime
from releasepass.pcsc import checked
from .test_oracle_phase34 import free_port, select
from .test_phase34 import provision, descriptor, send_sign, read_profile, PROFILE
from .test_card_controls import permit


@pytest.mark.skip(reason='Giao thức cũ: APDU cấp thẻ/xoay khóa phase 34 không còn trong applet hiện tại')
def test_oracle_archive_continues_after_32_and_revocation_survives_restart(tmp_path):
    from .card_harness import ROOT
    build=Path(os.environ.get('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card')))
    cap=build/'releasepass/card/javacard/card.cap'
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=cap)
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            select(client)
            info, point, key=provision(client)
            receipts=[]
            for index in range(33):
                checked(client.transmit(wire.command(0x20,b'123456')))
                if index==32:
                    ticket=wire.archive_ticket(info,32,32,wire.receipt_batch_hash(receipts))
                    checked(client.transmit(wire.command(0x43,wire.envelope(ticket,key.sign(ticket,ec.ECDSA(hashes.SHA256()))))))
                receipts.append(send_sign(client,descriptor(info),key))
        runtime.stop();runtime.start()
        with runtime.client() as client:
            select(client)
            checked(client.transmit(wire.command(0x20,b'123456')))
            assert read_profile(client)==PROFILE
            storage=checked(client.transmit(wire.command(0x13)))
            assert int.from_bytes(storage[19:21],'big')==1
            assert int.from_bytes(storage[27:35],'big')==33
            assert checked(client.transmit(wire.command(0x42,b'\x00\x00',extended=True)))==receipts[-1]
            packet=permit(client,info,key,flags=0)
            assert client.raw_transmit(wire.command(0x76,packet))==b'\x69\x84'
        runtime.stop();runtime.start()
        with runtime.client() as client:
            select(client)
            assert client.raw_transmit(wire.command(0x20,b'123456'))==b'\x69\x84'
            assert checked(client.raw_transmit(wire.command(0x11)))==point
    finally:
        runtime.stop()
