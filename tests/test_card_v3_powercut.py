"""Abrupt power loss before/after commits in native Oracle, isolated fault CAPs."""
import concurrent.futures
import shutil
import time

import pytest

from releasepass import protocol as wire, card_v3 as v3
from releasepass.oracle_runtime import OracleRuntime, ROOT
from scripts.build_card import build
from .test_oracle_phase34 import free_port
from .test_card_v3 import png
from .test_card_v3_native import select


@pytest.mark.skip(reason='Giao thức cũ: hạn mức (quota) đã bỏ khỏi applet hiện tại')
@pytest.mark.parametrize('kind', ['claim','spend','photo','pin'])
@pytest.mark.parametrize('committed',[False,True])
def test_native_power_loss_keeps_quota_receipt_photo_and_pin_consistent(tmp_path,kind,committed):
    sources=tmp_path/'src';shutil.copytree(ROOT/'card/src',sources)
    if kind in ('claim','spend'):
        source=sources/'releasepass/card/CardRecords.java'
        marker='// RECORDS_AFTER_COMMIT' if committed else '// RECORDS_BEFORE_TRANSACTION_COMMIT'
        count=1 if kind=='claim' else 2
        loop=f'while(work[2559]==0 && count=={count}) {{}}'
    elif kind=='photo':
        source=sources/'releasepass/card/CardRecords.java'
        marker='// PHOTO_AFTER_COMMIT' if committed else '// PHOTO_BEFORE_TRANSACTION_COMMIT'
        # Pause only when replacing an existing image, not the initial image.
        loop='while(work[2559]==0 && photoPages==2) {}'
    else:
        source=sources/'releasepass/card/ReleasePassApplet.java'
        marker='// PIN_CHANGE_AFTER_COMMIT' if committed else '// PIN_CHANGE_BEFORE_COMMIT'
        loop='while(scratch[2559]==0) {}'
    text=source.read_text(encoding='utf-8');assert text.count(marker)==1
    source.write_text(text.replace(marker,marker+'\n        '+loop),encoding='utf-8')
    cap=build(output_dir=tmp_path/'build',source_dir=sources)
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=cap)
    client=None
    old_photo=png(1000);new_photo=png(2000)
    try:
        runtime.start(create=True)
        client=runtime.client()
        card=select(client).provision()
        identity=card.info;point=card.point
        card.photo(old_photo)
        if kind!='claim': card.claim(3)
        if kind=='claim':
            packet,ticket=card.make_claim(3)
            ins=0x52;data=packet
        elif kind=='spend':
            card.pin();ins=0x40;data=card.packet(card.decision())
        elif kind=='pin':
            ins=0x22;data=b'\x06123456\x06654321'
        else:
            import hashlib
            upload=card.call(0x61,len(new_photo).to_bytes(2,'big')+b'\x02'+hashlib.sha256(new_photo).digest())
            for index in range(2):card.call(0x62,upload+index.to_bytes(2,'big')+new_photo[index*1000:(index+1)*1000])
            ins=0x63;data=upload
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(card.call,ins,data)
            time.sleep(1.5)
            assert not future.done(),'Fault applet did not pause at the intended commit point'
            runtime._terminate_owned()
            with pytest.raises(RuntimeError):future.result(timeout=25)
        try: client.close()
        except RuntimeError: pass
        client=None;runtime.stop();runtime.start()
        with runtime.client() as restored:
            card=select(restored);card.info=identity;card.point=point
            card.pin(b'654321' if kind=='pin' and committed else b'123456')
            assert v3.decode_profile(card.call(0x30))['job_title']=='Release manager'
            assert card.read_photo()==(new_photo if kind=='photo' and committed else old_photo)
            expected=(3,1,1)
            if kind=='claim': expected=(3,1,1) if committed else (0,0,0)
            if kind=='spend': expected=(2,1,2) if committed else (3,1,1)
            assert card.state()==expected
            count=int.from_bytes(card.call(0x13)[19:21],'big')
            assert count==expected[2]
            for index in range(count):card.verify(card.call(0x42,index.to_bytes(2,'big')))
    finally:
        if client:
            try:client.close()
            except RuntimeError:pass
        runtime.stop()
