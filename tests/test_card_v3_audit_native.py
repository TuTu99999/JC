"""Native Oracle regressions for the V3 logic audit."""
import concurrent.futures
import shutil
import time

import pytest

from releasepass import protocol as wire
from releasepass.oracle_runtime import OracleRuntime, ROOT
from scripts.build_card import build
from .test_oracle_phase34 import free_port
from .test_card_v3_native import select, candidate_cap
from .test_card_v3 import png
from . import test_card_v3_audit as audit


def test_native_short_responses_never_commit_business_mutations(tmp_path):
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=candidate_cap())
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            card=select(client).provision()
            audit.test_short_le_claim_does_not_credit_or_consume_counter(card)
            audit.test_short_le_decision_does_not_spend_or_append_receipt(card)
            audit.test_short_le_rotation_does_not_switch_key(card)
            audit.test_short_le_photo_begin_preserves_existing_upload(card)
    finally:runtime.stop()


@pytest.mark.skip(reason='Giao thức cũ: hạn mức (quota) đã bỏ khỏi applet hiện tại')
@pytest.mark.parametrize('committed',[False,True])
def test_native_second_rotation_proof_matches_committed_key_after_powercut(tmp_path,committed):
    sources=tmp_path/'src';shutil.copytree(ROOT/'card/src',sources)
    source=sources/'releasepass/card/ReleasePassApplet.java'
    text=source.read_text(encoding='utf-8')
    text=text.replace('private final OwnerPIN pin','private boolean auditPaused;\n    private final OwnerPIN pin')
    marker='// ROTATION_AFTER_COMMIT' if committed else '// ROTATION_BEFORE_COMMIT'
    expected=3 if committed else 2
    assert text.count(marker)==1
    pause=f'if(!auditPaused && identity[1]=={expected}) {{ auditPaused=true; while(scratch[2559]==0) {{}} }}'
    source.write_text(text.replace(marker,marker+'\n        '+pause),encoding='utf-8')
    cap=build(output_dir=tmp_path/'build',source_dir=sources)
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=cap)
    client=None
    try:
        runtime.start(create=True);client=runtime.client();card=select(client).provision()
        card.claim(5);card.photo(png(1000));state=card.state()
        ticket,packet=audit.rotation_packet(card,2)
        first=card.call(0x71,packet)
        proof=wire.decode_rotation_proof(first)
        card.point=bytes.fromhex(proof['public_key_hex'])
        card.info=wire.decode_info(card.call(0x10));card.pin()
        info=card.info.copy();point=card.point
        ticket,packet=audit.rotation_packet(card,3)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(card.call,0x71,packet)
            time.sleep(1.5)
            assert not future.done(),'Second-rotation fault hook did not pause'
            runtime._terminate_owned()
            with pytest.raises(RuntimeError):future.result(timeout=25)
        try:client.close()
        except RuntimeError:pass
        client=None;runtime.stop();runtime.start()
        with runtime.client() as restored:
            card=select(restored);card.info=info;card.point=point;card.pin()
            current=wire.decode_info(card.call(0x10))
            public=card.call(0x11)
            saved=card.call(0x72)
            saved_proof=wire.decode_rotation_proof(saved)
            assert bytes.fromhex(saved_proof['public_key_hex'])==public
            assert current['key_version']==expected
            if not committed:assert saved==first
            assert card.state()==state and card.read_photo()==png(1000)
            # Retry must either apply the uncommitted switch or return the committed proof.
            card.pin();result=card.call(0x71,packet)
            applied=wire.decode_rotation_proof(result)
            new_public=card.call(0x11)
            assert bytes.fromhex(applied['public_key_hex'])==new_public
            assert wire.decode_info(card.call(0x10))['key_version']==3
            wire.verify(point,bytes.fromhex(applied['old_signature_hex']),wire.ROTATE_OLD_DOMAIN+ticket+new_public)
            wire.verify(new_public,bytes.fromhex(applied['new_signature_hex']),wire.ROTATE_NEW_DOMAIN+ticket+new_public)
            card.pin();assert card.call(0x71,packet)==result
            assert card.state()==state
    finally:
        if client:
            try:client.close()
            except RuntimeError:pass
        runtime.stop()


def test_native_full_receipt_and_photo_banks_rekey_together(tmp_path):
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=candidate_cap())
    image=png()
    try:
        runtime.start(create=True)
        with runtime.client() as client:
            card=select(client).provision();info=card.info;point=card.point
            _,_,grant=card.claim(34);saved=[grant]
            card.photo(image)
            for i in range(31):saved.append(card.sign()[1])
            assert card.state()==(3,1,32)
            card.call(0x22,b'\x06123456\x06654321')
        runtime.stop();runtime.start()
        with runtime.client() as client:
            card=select(client);card.info=info;card.point=point;card.pin(b'654321')
            assert card.state()==(3,1,32) and card.read_photo()==image
            for index,raw in enumerate(saved):
                assert card.call(0x42,index.to_bytes(2,'big'))==raw
                card.verify(raw)
            raw=card.decision();packet=card.packet(raw)
            assert card.call(0x40,packet,ok=False)==b'\x6a\x84'
            assert card.state()==(3,1,32)
            assert len(card.archive())==32
            card.pin(b'654321')
            receipt=card.call(0x40,card.packet(raw))
            card.verify(receipt)
            assert card.state()==(2,1,33) and card.read_photo()==image
    finally:runtime.stop()
