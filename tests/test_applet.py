import hashlib,hmac,json
from pathlib import Path
import pytest
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from cryptography.hazmat.primitives.cmac import CMAC
from releasepass import protocol as wire
from releasepass.pcsc import checked,CardError
from .card_harness import AppletHarness,select,ROOT

@pytest.fixture
def card():
    h=AppletHarness();h.connect(h.readers()[0]);assert select(h,wire.AID)==b'\x90\x00'
    yield h
    h.close()

def personalize(card):
    import uuid,secrets
    ticket=wire.enroll_ticket(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),1,secrets.token_bytes(32))
    key=serialization.load_pem_private_key((ROOT/'data/backend-key.pem').read_bytes(),None)
    signed=key.sign(ticket,ec.ECDSA(hashes.SHA256()))
    result=checked(card.transmit(wire.command(0x70,wire.envelope(ticket,signed)+b'\x06123456')))
    assert int.from_bytes(result[65:67],'big')==len(result[67:])
    wire.verify(result[:65],result[67:],wire.PROOF_DOMAIN+ticket)
    return ticket,result[:65],key

def test_personalize_and_pin_retry_reset(card):
    assert not wire.decode_info(checked(card.transmit(wire.command(0x10))))['personalized']
    ticket,point,key=personalize(card)
    info=wire.decode_info(checked(card.transmit(wire.command(0x10))))
    assert info['personalized'] and not info['verified'] and info['key_version']==1
    assert info['card_id']==str(__import__('uuid').UUID(bytes=ticket[29:45]))
    assert checked(card.transmit(wire.command(0x11)))==point
    assert card.transmit(wire.command(0x12))[-2:]==b'\x69\x82'
    checked(card.transmit(wire.command(0x20,b'123456')))
    assert wire.decode_info(checked(card.transmit(wire.command(0x10))))['verified']
    checked(card.transmit(wire.command(0x21)))
    for remaining in (2,1,0):
        assert int.from_bytes(card.transmit(wire.command(0x20,b'000000'))[-2:],'big')==0x63c0|remaining
        card.disconnect();card.connect(card.readers()[0]);assert select(card,wire.AID)==b'\x90\x00'
    assert card.transmit(wire.command(0x20,b'123456'))[-2:]==b'\x69\x83'
    assert checked(card.transmit(wire.command(0x11)))==point

def test_forged_personalization_rejected(card):
    import uuid,secrets
    ticket=wire.enroll_ticket(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),1,secrets.token_bytes(32))
    wrong=ec.generate_private_key(ec.SECP256R1()).sign(ticket,ec.ECDSA(hashes.SHA256()))
    assert card.transmit(wire.command(0x70,wire.envelope(ticket,wrong)+b'\x06123456'))[-2:]==b'\x69\x82'
    assert not wire.decode_info(checked(card.transmit(wire.command(0x10))))['personalized']

def test_malformed_apdu_and_reset_removes_auth(card):
    personalize(card)
    assert card.transmit(bytes.fromhex('8110000000'))[-2:]==b'\x6e\x00'
    assert card.transmit(bytes.fromhex('8010010000'))[-2:]==b'\x6a\x86'
    assert card.transmit(wire.command(0x20,b'12'))[-2:]==b'\x67\x00'
    assert card.transmit(wire.command(0x20,b'abcdef'))[-2:]==b'\x6a\x80'
    assert wire.decode_info(checked(card.transmit(wire.command(0x10))))['retries']==3
    checked(card.transmit(wire.command(0x20,b'123456')))
    card.disconnect();card.connect(card.readers()[0]);assert select(card,wire.AID)==b'\x90\x00'
    assert not wire.decode_info(checked(card.transmit(wire.command(0x10))))['verified']
    assert card.transmit(wire.command(0x12))[-2:]==b'\x69\x82'

def test_authentication_domain_identity_and_one_pin_permission(card):
    import uuid,secrets,time
    ticket,point,key=personalize(card)
    info=wire.decode_info(checked(card.transmit(wire.command(0x10))))
    body=wire.auth_ticket(str(uuid.uuid4()),info['card_id'],info['user_id'],int(time.time())+60,secrets.token_bytes(32),secrets.token_bytes(32))
    packet=wire.envelope(body,key.sign(body,ec.ECDSA(hashes.SHA256())))
    assert card.transmit(wire.command(0x23,packet))[-2:]==b'\x69\x82'
    checked(card.transmit(wire.command(0x20,b'123456')))
    signature=checked(card.transmit(wire.command(0x23,packet)))
    wire.verify(point,signature,wire.AUTH_PROOF_DOMAIN+body)
    assert card.transmit(wire.command(0x23,packet))[-2:]==b'\x69\x82'
    # An auth ticket cannot be used as a release decision descriptor.
    assert card.transmit(wire.command(0x40,body))[-2:]==b'\x6a\x80'

def test_diagnostic_crypto_and_extended_apdu(card):
    assert select(card,bytes.fromhex('F052454C5041535302'))==b'\x90\x00'
    for length in (256,512,4096):
        payload=bytes(i%251 for i in range(length))
        assert checked(card.transmit(wire.command(0x61,payload,extended=True)))==hashlib.sha256(payload).digest()
    key=bytes(range(16));iv=bytes(16);message=bytes(range(16))
    expected=Cipher(algorithms.AES(key),modes.CBC(iv)).encryptor().update(message)
    assert checked(card.transmit(wire.command(0x62,key+iv+message)))==expected
    cmac=CMAC(algorithms.AES(key));cmac.update(message)
    assert checked(card.transmit(wire.command(0x63,key+message)))==cmac.finalize()
    hkey=bytes(range(32));assert checked(card.transmit(wire.command(0x64,hkey+message)))==hmac.digest(hkey,message,'sha256')
    point=checked(card.transmit(wire.command(0x65)))
    signature=checked(card.transmit(wire.command(0x66,b'phase1-independent-verification')))
    wire.verify(point,signature,b'phase1-independent-verification')
    assert checked(card.transmit(wire.command(0x67)))!=checked(card.transmit(wire.command(0x67)))
    password=b'password';salt=b'salt'
    payload=(1000).to_bytes(2,'big')+bytes([len(password),len(salt)])+password+salt
    assert checked(card.transmit(wire.command(0x68,payload)))==hashlib.pbkdf2_hmac('sha256',password,salt,1000,32)
    before=int.from_bytes(checked(card.transmit(wire.command(0x69))),'big')
    card.disconnect();card.connect(card.readers()[0]);assert select(card,bytes.fromhex('F052454C5041535302'))==b'\x90\x00'
    assert int.from_bytes(checked(card.transmit(wire.command(0x69))),'big')==before+1


def test_on_card_hmac_rfc4231_and_key_boundaries(card):
    aid=bytes.fromhex('F052454C5041535302')
    assert select(card,aid)==b'\x90\x00'
    # RFC 4231 cases 1/2, long keys, and SHA-256 block boundaries.
    vectors=[
        (b'\x0b'*20,b'Hi There','b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7'),
        (b'Jefe',b'what do ya want for nothing?','5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843'),
        (b'',b'',None),
        (bytes(range(64)),bytes(range(65)),None),
        (bytes(range(65)),bytes(range(64)),None),
        (b'\xaa'*131,b'Test Using Larger Than Block-Size Key - Hash Key First',None),
    ]
    for key,message,known in vectors:
        expected=hmac.digest(key,message,'sha256')
        if known:assert expected.hex()==known
        packet=len(key).to_bytes(2,'big')+key+message
        assert checked(card.transmit(wire.command(0x6a,packet)))==expected
    # A malformed key length must be rejected before using the HMAC state.
    assert card.transmit(wire.command(0x6a,b'\x00\x04abc'))[-2:]==b'\x6a\x80'
    card.disconnect();card.connect(card.readers()[0]);assert select(card,aid)==b'\x90\x00'
    assert checked(card.transmit(wire.command(0x6a,b'\x00\x01kx')))==hmac.digest(b'k',b'x','sha256')


def test_on_card_pbkdf2_password_salt_boundaries(card):
    assert select(card,bytes.fromhex('F052454C5041535302'))==b'\x90\x00'
    for password,salt,rounds in [(b'p',b's',1),(b'password',b'salt',100),
                                 (b'P'*64,b'S'*32,1000)]:
        payload=rounds.to_bytes(2,'big')+bytes([len(password),len(salt)])+password+salt
        assert checked(card.transmit(wire.command(0x68,payload)))==hashlib.pbkdf2_hmac('sha256',password,salt,rounds,32)
    assert card.transmit(wire.command(0x68,b'\x00\x00\x01\x01ps'))[-2:]==b'\x6a\x80'
