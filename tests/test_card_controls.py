"""Raw APDU authorization, safe archive acknowledgements and backend evidence."""
import hashlib
import time
import uuid

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from releasepass import protocol as wire
from releasepass.pcsc import checked
from .test_phase34 import secured_card, descriptor, send_sign, sign_packet, verify_receipt
from .test_releases import prepared


def permit(card, info, key, instruction=0x30, payload=b'', **changes):
    transmit=card.raw_transmit
    nonce=checked(transmit(wire.command(0x75)))
    now=int(time.time())
    arguments={'issued_at':now,'key_expires_at':now+3600,'pin_expires_at':now+3600,'flags':7}
    arguments.update(changes)
    ticket=wire.card_grant(info,nonce,instruction,payload,**arguments)
    packet=wire.envelope(ticket,key.sign(ticket,ec.ECDSA(hashes.SHA256())))
    return packet


def test_raw_pin_alone_cannot_read_and_grant_is_bound_to_operation_and_payload(secured_card):
    card, info, _, key=secured_card
    raw=card.raw_transmit
    assert raw(wire.command(0x30,extended=True))==b'\x69\x82'
    grant=permit(card,info,key)
    checked(raw(wire.command(0x76,grant)))
    assert checked(raw(wire.command(0x30,extended=True)))
    assert raw(wire.command(0x30,extended=True))==b'\x69\x82'
    assert raw(wire.command(0x76,grant))==b'\x69\x82'
    grant=permit(card,info,key,instruction=0x31,payload=b'original')
    checked(raw(wire.command(0x76,grant)))
    assert raw(wire.command(0x31,b'changed'))==b'\x69\x82'


@pytest.mark.parametrize('changes',[{'flags':1},{'flags':3},{'key_expires_at':1},{'pin_expires_at':1}])
def test_card_itself_rejects_missing_role_or_expired_key_pin(secured_card,changes):
    card, info, _, key=secured_card
    packet=permit(card,info,key,**changes)
    assert card.raw_transmit(wire.command(0x76,packet))==b'\x69\x82'
    assert card.raw_transmit(wire.command(0x30,extended=True))==b'\x69\x82'


def test_signed_revocation_latches_across_reset_and_blocks_pin_and_future_grants(secured_card):
    card, info, _, key=secured_card
    packet=permit(card,info,key,flags=0)
    assert card.raw_transmit(wire.command(0x76,packet))==b'\x69\x84'
    card.disconnect();card.connect(card.readers()[0])
    checked(card.raw_transmit(bytes.fromhex('00A4040009')+wire.AID))
    assert card.raw_transmit(wire.command(0x20,b'123456'))==b'\x69\x84'
    assert card.raw_transmit(wire.command(0x75))==b'\x69\x84'


def test_archive_requires_exact_signed_evidence_and_keeps_sign_counter(secured_card):
    card, info, point, key=secured_card
    receipts=[]
    for index in range(33):
        checked(card.transmit(wire.command(0x20,b'123456')))
        if index==32:
            ticket=wire.archive_ticket(info,32,32,wire.receipt_batch_hash(receipts))
            bad=wire.archive_ticket(info,32,32,b'x'*32)
            assert card.transmit(wire.command(0x43,wire.envelope(bad,key.sign(bad,ec.ECDSA(hashes.SHA256())))))==b'\x69\x82'
            assert int.from_bytes(checked(card.transmit(wire.command(0x13)))[19:21],'big')==32
            checked(card.transmit(wire.command(0x43,wire.envelope(ticket,key.sign(ticket,ec.ECDSA(hashes.SHA256()))))))
            storage=checked(card.transmit(wire.command(0x13)))
            assert int.from_bytes(storage[19:21],'big')==0
            assert int.from_bytes(storage[27:35],'big')==32
        receipt=send_sign(card,descriptor(info),key)
        assert verify_receipt(receipt,point)['sign_counter']==str(index+1)
        receipts.append(receipt)
    assert int.from_bytes(checked(card.transmit(wire.command(0x13)))[19:21],'big')==1


def test_backend_archives_verified_receipts_idempotently_and_rejects_forgery(prepared):
    (client, app, credentials, tokens),_,_, card, key=prepared
    info={'card_id':card['id'],'user_id':card['user_id'],'key_version':card['key_version']}
    receipts=[]
    for counter in (1,2):
        raw=descriptor(info)
        signature=key.sign(wire.signing_input(raw,counter),ec.ECDSA(hashes.SHA256()))
        receipts.append(b'\x01'+len(raw).to_bytes(2,'big')+raw+counter.to_bytes(8,'big')+bytes([len(signature)])+signature)
    url=f"/cards/{card['id']}/receipt-archives"
    body={'receipts_hex':[raw.hex() for raw in receipts]}
    result=client.post(url,headers=tokens['approver'],json=body)
    assert result.status_code==200,result.text
    acknowledgement=result.json()
    wire.verify(wire.public_point(app.state.key.public_key()),bytes.fromhex(acknowledgement['signature_hex']),
                wire.archive_ticket(info,2,2,wire.receipt_batch_hash(receipts)))
    assert client.post(url,headers=tokens['approver'],json=body).status_code==200
    assert client.get(url,headers=tokens['approver']).json()['total']==2
    assert client.get(url,headers=tokens['developer']).status_code==403
    corrupted=receipts[0][:-1]+bytes([receipts[0][-1]^1])
    assert client.post(url,headers=tokens['approver'],json={'receipts_hex':[corrupted.hex()]}).status_code==400
    assert client.get(url,headers=tokens['approver']).json()['total']==2


def test_backend_grants_carry_role_and_revocation_in_signed_ticket(prepared):
    (client, app, credentials, tokens),_,_, card, _=prepared
    url=f"/cards/{card['id']}/operation-grants"
    body={'nonce_hex':'ab'*32,'operation':0x30,'payload_sha256':hashlib.sha256(b'').hexdigest(),'key_version':card['key_version']}
    grant=client.post(url,headers=tokens['approver'],json=body)
    assert grant.status_code==200,grant.text
    result=grant.json()
    wire.verify(wire.public_point(app.state.key.public_key()),bytes.fromhex(result['signature_hex']),bytes.fromhex(result['ticket_hex']))
    assert client.post(url,headers=tokens['developer'],json=body).status_code==403
    assert client.post(url,headers=tokens['admin'],json=body).status_code==403
    assert client.post(f"/cards/{card['id']}/revoke",headers=tokens['admin'],json={'reason':'Control test'}).status_code==200
    denied=client.post(url,headers=tokens['admin'],json=body).json()
    ticket=bytes.fromhex(denied['ticket_hex'])
    assert ticket[len(wire.CARD_GRANT_DOMAIN)+67]&1==0
