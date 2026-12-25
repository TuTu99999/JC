"""V3 card contract tests. Test authority signs tickets; no HTTP/UI changes."""
import hashlib
import json
import os
import secrets
import struct
import time
import uuid
import zlib

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from releasepass import protocol as wire, card_v3 as v3
from releasepass.pcsc import checked
from .card_harness import AppletHarness, ROOT, select
from .test_phase34 import PROFILE, descriptor as old_descriptor


class CardPort:
    def __init__(self, transport):
        self.transport=transport
        self.key=serialization.load_pem_private_key((ROOT/'data/backend-key.pem').read_bytes(),None)
        self.info=None

    def sign_envelope(self, ticket):
        return wire.envelope(ticket,self.key.sign(ticket,ec.ECDSA(hashes.SHA256())))

    def call(self, ins, data=b'', *, flags=15, permit=True, ok=True):
        if permit and ins in v3.GUARDED_COMMANDS:
            info=wire.decode_info(checked(self.transport.transmit(wire.command(0x10))))
            nonce=checked(self.transport.transmit(wire.command(0x75)))
            ticket=v3.card_grant(info,nonce,ins,data,int(time.time()),flags=flags)
            checked(self.transport.transmit(wire.command(0x76,self.sign_envelope(ticket))))
        raw=self.transport.transmit(v3.command(ins,data,extended=True))
        return checked(raw) if ok else raw

    def provision(self):
        ticket=wire.enroll_ticket(str(uuid.uuid4()),str(uuid.uuid4()),str(uuid.uuid4()),1,secrets.token_bytes(32))
        profile=v3.profile(PROFILE|{'job_title':'Release manager'})
        proof=self.call(0x70,self.sign_envelope(ticket)+b'\x06123456'+len(profile).to_bytes(2,'big')+profile)
        self.point=proof[:65]
        self.info=wire.decode_info(self.call(0x10))
        self.pin()
        return self

    def pin(self, value=b'123456'):
        self.call(0x20,value)

    def state(self):
        return struct.unpack('>QQQ',self.call(0x50))

    def make_claim(self, amount=2, **overrides):
        self.pin()
        nonce_state=self.call(0x51)
        balance,seq,counter=struct.unpack('>QQQ',nonce_state[32:])
        fields=dict(info=self.info,grant_id=str(uuid.uuid4()),sequence=seq+1,amount=amount,
                    balance=balance,nonce=nonce_state[:32],issued=int(time.time()),expires=int(time.time())+600,
                    admin_id=str(uuid.uuid4()),operation_id=str(uuid.uuid4()))
        fields.update(overrides)
        ticket=v3.quota_ticket(**fields)
        return self.sign_envelope(ticket),ticket

    def claim(self, amount=2):
        packet,ticket=self.make_claim(amount)
        raw=self.call(0x52,packet)
        self.verify(raw)
        return packet,ticket,raw

    def decision(self, action=1, **extra):
        if action==2:
            extra=dict(from_deployment_id=str(uuid.uuid4()),reason_hash='cc'*32)|extra
        elif action==3:
            extra=dict(approval_to_revoke_id=str(uuid.uuid4()),original_descriptor_hash='ab'*32,reason_hash='cd'*32)|extra
        raw=old_descriptor(self.info,action=action,**extra)
        return v3.descriptor(raw,str(uuid.uuid4()),hashlib.sha256(b'policy').digest(),hashlib.sha256(b'comparison').digest(),2)

    def packet(self, raw):
        balance,seq,counter=self.state()
        now=int(time.time())
        ticket=v3.decision_ticket(raw,counter,now,now+600)
        return len(raw).to_bytes(2,'big')+raw+self.sign_envelope(ticket)

    def sign(self, raw=None):
        self.pin()
        raw=self.decision() if raw is None else raw
        packet=self.packet(raw)
        receipt=self.call(0x40,packet)
        self.verify(receipt)
        return packet,receipt

    def verify(self, raw):
        decoded=v3.receipt(raw)
        wire.verify(self.point,decoded['signature'],decoded['signing_input'])
        return decoded

    def archive(self):
        count=int.from_bytes(self.call(0x13)[19:21],'big')
        raws=[self.call(0x42,i.to_bytes(2,'big')) for i in range(count)]
        ticket=wire.archive_ticket(self.info,count,self.state()[2],wire.receipt_batch_hash(raws))
        self.call(0x43,self.sign_envelope(ticket))
        return raws

    def photo(self, raw):
        begin=len(raw).to_bytes(2,'big')+b'\x02'+hashlib.sha256(raw).digest()
        upload=self.call(0x61,begin)
        for i in range(0,len(raw),1000):
            self.call(0x62,upload+(i//1000).to_bytes(2,'big')+raw[i:i+1000])
        self.call(0x63,upload)
        return upload

    def read_photo(self):
        meta=self.call(0x60)
        size=int.from_bytes(meta[:2],'big')
        raw=b''.join(self.call(0x64,i.to_bytes(2,'big')) for i in range((size+999)//1000))
        assert len(raw)==size
        if size: assert hashlib.sha256(raw).digest()==meta[3:35]
        return raw


def png(size=32000):
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    header=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))
    image=chunk(b'IDAT',zlib.compress(b'\x00\xff\x00\x00'))
    end=chunk(b'IEND',b'')
    pad=size-len(header+image+end)-12
    return header+image+chunk(b'tEXt',b'x\0'+b'A'*(pad-2))+end


@pytest.fixture
def card(monkeypatch):
    if not os.environ.get('RELEASEPASS_TEST_CARD_BUILD'):
        monkeypatch.setenv('RELEASEPASS_TEST_CARD_BUILD',str(ROOT/'build/card-v3'))
    transport=AppletHarness(auto_authorize=False)
    try:
        transport.connect(transport.readers()[0]); checked(select(transport,wire.AID))
        yield CardPort(transport).provision()
    finally:
        transport.close()


def test_profile_title_photo_capability_and_immutable_identity(card):
    assert card.call(0x15)==b'\x03'
    assert card.call(0x16)[:11]==bytes.fromhex('030201017d0003e8028020')
    assert v3.decode_profile(card.call(0x30))==PROFILE|{'job_title':'Release manager'}
    changed=v3.profile(PROFILE|{'job_title':'Director'})
    card.call(0x31,changed)
    assert v3.decode_profile(card.call(0x30))['job_title']=='Director'
    bad=v3.profile(PROFILE|{'job_title':'Director','employee_code':'FAKE'})
    assert card.call(0x31,bad,ok=False)==b'\x6a\x80'
    assert card.state()==(0,0,0)


def test_quota_requires_pin_signed_ticket_and_is_idempotent(card):
    assert card.call(0x50,permit=False,ok=False)==b'\x69\x82'
    card.pin()
    packet=card.packet(card.decision())
    assert card.call(0x40,packet,ok=False)==b'\x6a\x85'
    packet,ticket,raw=card.claim(5)
    result=card.verify(raw)
    assert (result['before'],result['after'],result['counter'])==(0,5,1)
    assert card.state()==(5,1,1)
    assert card.call(0x52,packet)==raw
    assert card.state()==(5,1,1)
    damaged=bytearray(packet); damaged[-2]^=1
    assert card.call(0x52,damaged,ok=False)==b'\x69\x82'
    assert card.state()==(5,1,1)
    assert card.call(0x53,hashlib.sha256(ticket).digest())==raw


@pytest.mark.parametrize('change', ['owner','card','version','sequence','balance','nonce','expired','zero','overflow'])
def test_bad_claims_do_not_change_state(card,change):
    if change=='overflow': card.claim(0xffffffffffffffff)
    before=card.state()
    kwargs={}
    if change in ('owner','card','version'):
        info=card.info.copy()
        info[{'owner':'user_id','card':'card_id','version':'key_version'}[change]]=2 if change=='version' else str(uuid.uuid4())
        kwargs['info']=info
    elif change=='sequence': kwargs['sequence']=7
    elif change=='balance': kwargs['balance']=12
    elif change=='nonce': kwargs['nonce']=secrets.token_bytes(32)
    elif change=='expired': kwargs|={'issued':int(time.time())-300,'expires':int(time.time())-1}
    packet,ticket=card.make_claim(1,**kwargs)
    if change=='zero':
        start=len(v3.QUOTA_GRANT_DOMAIN)+58
        ticket=ticket[:start]+b'\0'*8+ticket[start+8:]
        packet=card.sign_envelope(ticket)
    assert card.call(0x52,packet,ok=False)[-2:] in (b'\x69\x82',b'\x69\x85',b'\x6a\x80')
    assert card.state()==before


def test_decisions_spend_once_bind_context_and_revocation_is_free(card):
    card.claim(2)
    packet,saved=card.sign()
    result=card.verify(saved)
    assert (result['before'],result['after'],result['counter'])==(2,1,2)
    assert v3.decode_descriptor(result['body'])['required_approvals']==2
    assert card.call(0x40,packet)==saved
    assert card.state()==(1,1,2)
    card.sign(card.decision(action=2))
    assert card.state()==(0,1,3)
    card.pin()
    assert card.call(0x40,card.packet(card.decision()),ok=False)==b'\x6a\x85'
    packet,raw=card.sign(card.decision(action=3))
    result=card.verify(raw)
    assert (result['before'],result['after'])==(0,0)
    assert card.state()==(0,1,4)


def test_project_grant_denial_and_context_tamper_block_new_signature(card):
    card.claim()
    card.pin()
    packet=card.packet(card.decision())
    assert card.call(0x40,packet,flags=7,ok=False)==b'\x69\x82'
    assert card.state()==(2,1,1)
    card.pin()
    tampered=bytearray(packet);tampered[100]^=1
    assert card.call(0x40,tampered,ok=False)[-2:] in (b'\x69\x82',b'\x6a\x80')
    assert card.state()==(2,1,1)
    card.sign(card.decision(action=3))
    assert card.state()==(2,1,2)


def test_archive_preserves_quota_counter_and_claim_replay_protection(card):
    grant,ticket,claim=card.claim(32)
    old_packet=None
    for index in range(31):
        packet,raw=card.sign()
        if index==0: old_packet=packet
    assert card.state()==(1,1,32)
    assert len(card.archive())==32
    assert card.state()==(1,1,32)
    assert card.call(0x52,grant)==claim
    card.pin()
    assert card.call(0x40,old_packet,ok=False)==b'\x69\x85'
    card.sign()
    assert card.state()==(0,1,33)
    second,ticket2,raw2=card.claim(3)
    card.pin()
    assert card.call(0x52,grant,ok=False)[-2:] in (b'\x69\x82',b'\x69\x85')
    assert card.state()==(3,2,34)


def test_max_photo_encryption_retry_atomic_commit_and_pin_rekey(card):
    photo=png()
    card.photo(photo)
    assert card.read_photo()==photo
    card.claim(3)
    card.sign()
    before=card.state()
    dump=json.loads(card.transport.exchange('DUMP 35'))
    assert photo[:200].hex() not in dump['record']
    metadata=card.call(0x60)
    smaller=png(2000)
    upload=card.call(0x61,len(smaller).to_bytes(2,'big')+b'\x02'+hashlib.sha256(smaller).digest())
    block=upload+b'\0\0'+smaller[:1000]
    card.call(0x62,block);card.call(0x62,block)
    assert card.call(0x63,upload,ok=False)==b'\x69\x85'
    assert card.read_photo()==photo
    assert card.call(0x60)==metadata
    card.call(0x65)
    card.call(0x22,b'\x06123456\x06654321')
    assert card.call(0x20,b'123456',ok=False)==b'\x63\xc2'
    card.pin(b'654321')
    assert card.read_photo()==photo
    assert v3.decode_profile(card.call(0x30))['job_title']=='Release manager'
    assert card.state()==before
    after=json.loads(card.transport.exchange('DUMP 35'))
    assert dump['salts'] != after['salts']
    if dump.get('pin_capsules'):
        assert dump['record'] == after['record']
        assert dump['pin_capsules'] != after['pin_capsules']
    else:
        assert dump['record'] != after['record']


def test_photo_validation_failed_hash_and_interrupted_upload_keep_old_image(card):
    photo=png(2100);card.photo(photo)
    assert card.call(0x61,b'\x7d\x01\x02'+b'a'*32,ok=False)==b'\x6a\x80'
    new=png(1000)
    upload=card.call(0x61,b'\x03\xe8\x02'+b'a'*32)
    assert card.call(0x62,upload+b'\0\1'+new,ok=False)==b'\x6a\x80'
    card.call(0x62,upload+b'\0\0'+new)
    assert card.call(0x63,upload,ok=False)==b'\x6a\x80'
    assert card.read_photo()==photo
    card.call(0x21);card.pin()
    assert card.call(0x63,upload,ok=False)==b'\x69\x85'
    assert card.read_photo()==photo


def test_quota_ciphertext_integrity_is_enforced(card):
    card.claim()
    dump=json.loads(card.transport.exchange('DUMP 33'))
    assert v3.QUOTA_GRANT_DOMAIN.hex() not in dump['record']
    assert card.transport.exchange('TAMPER 33 26')=='OK'
    assert card.call(0x50,ok=False)==b'\x69\x85'


def test_independent_aes_cmac_decrypts_profile_photo_and_quota_only_with_correct_keys(card):
    import hmac
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.hazmat.primitives.cmac import CMAC
    photo=png(1000);card.photo(photo)
    card.claim(17)
    for record in (0,33,35):
        snapshot=json.loads(card.transport.exchange('DUMP '+str(record)))
        raw=bytes.fromhex(snapshot['record'])
        secret=bytes.fromhex(snapshot['secret'])
        salt=bytes.fromhex(snapshot['salts'])[snapshot['salt_slot']*16:][:16]
        base=hashlib.pbkdf2_hmac('sha256',b'123456',salt,10000,32)
        if snapshot.get('pin_capsules'):
            from .test_card_v3_envelope import open_test_envelope
            keys = open_test_envelope(snapshot, b'123456')
            enc, mac = keys[:16], keys[16:]
        else:
            enc=hmac.digest(secret,wire.KDF_ENC_DOMAIN+base,'sha256')[:16]
            mac=hmac.digest(secret,wire.KDF_MAC_DOMAIN+base,'sha256')[:16]
        length=int.from_bytes(raw[24:26],'big')
        tag=CMAC(algorithms.AES(mac));tag.update(raw[:26+length]);tag.verify(raw[26+length:42+length])
        plain=Cipher(algorithms.AES(enc),modes.CBC(raw[8:24])).decryptor().update(raw[26:26+length])
        plain=plain.rstrip(b'\0').removesuffix(b'\x80')
        if record==0: assert plain==v3.profile(PROFILE|{'job_title':'Release manager'})
        if record==33: assert int.from_bytes(plain[:8],'big')==17 and v3.QUOTA_GRANT_DOMAIN in plain
        if record==35: assert plain==photo
    assert card.transport.exchange('TAMPER 35 26')=='OK'
    assert card.call(0x64,b'\0\0',ok=False)==b'\x69\x85'


def test_deselect_requires_pin_and_new_online_grant_and_pin_block_survives_reset(card):
    packet,ticket=card.make_claim()
    card.call(0x21)
    assert card.call(0x52,packet,ok=False)==b'\x69\x82'
    card.pin()
    assert card.state()==(0,0,0)
    assert card.call(0x52,packet,ok=False)==b'\x69\x82'
    for remaining in (2,1,0):
        assert card.call(0x20,b'999999',ok=False)==(0x63c0|remaining).to_bytes(2,'big')
    card.transport.disconnect();card.transport.connect(card.transport.readers()[0]);checked(select(card.transport,wire.AID))
    assert card.call(0x20,b'123456',ok=False)==b'\x69\x83'


def test_key_rollover_keeps_encrypted_quota_photo_and_counter(card):
    from cryptography.exceptions import InvalidSignature
    card.claim(7);card.photo(png(1000));_,receipt=card.sign()
    before=card.state();old=card.point
    fields=v3.receipt(receipt)
    changed=bytearray(fields['signing_input']);changed[len(v3.DECISION_SIGNATURE_DOMAIN)+23]^=1
    with pytest.raises(InvalidSignature):wire.verify(old,fields['signature'],changed)
    card.pin()
    ticket=wire.rotation_ticket(str(uuid.uuid4()),card.info['card_id'],card.info['user_id'],1,2,old,secrets.token_bytes(32))
    proof=wire.decode_rotation_proof(card.call(0x71,card.sign_envelope(ticket)))
    point=bytes.fromhex(proof['public_key_hex'])
    wire.verify(old,bytes.fromhex(proof['old_signature_hex']),wire.ROTATE_OLD_DOMAIN+ticket+point)
    wire.verify(point,bytes.fromhex(proof['new_signature_hex']),wire.ROTATE_NEW_DOMAIN+ticket+point)
    card.info=wire.decode_info(card.call(0x10));card.point=point
    assert card.info['key_version']==2 and point!=old
    card.pin()
    assert card.state()==before and card.read_photo()==png(1000)
    card.claim(1)
    assert card.state()==(7,2,3)


def test_large_profile_and_descriptor_fit_disjoint_apdu_workspaces(card):
    profile=PROFILE|{'display_name':'N'*128,'email':'e'*128,'department':'D'*128,'job_title':'J'*128}
    encoded=v3.profile(profile)
    assert len(encoded)>512
    card.call(0x31,encoded)
    assert v3.decode_profile(card.call(0x30))==profile
    card.claim(1)
    raw=card.decision(package_name='a'+'b'*250+'.app',version_name='v'*64)
    assert 800<len(raw)<=900
    _,receipt=card.sign(raw)
    assert card.verify(receipt)['body']==raw
    assert card.state()==(0,1,2)
