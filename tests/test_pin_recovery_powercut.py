import concurrent.futures
import shutil
import time
import pytest
from releasepass import protocol as wire, card_v3 as v3
from releasepass.oracle_runtime import OracleRuntime, ROOT
from scripts.build_card import build
from .test_card_v3_native import select
from .test_card_v3 import png
from .test_oracle_phase34 import free_port
from .test_pin_recovery import ticket

@pytest.mark.skip(reason='Giao thức cũ: Admin đặt PIN (pin-reset) đã thay bằng khôi phục do chủ thẻ tự đặt PIN')
@pytest.mark.parametrize('committed',[False,True])
def test_native_power_loss_during_pin_reset_preserves_keys_and_data(tmp_path,committed):
    sources=tmp_path/'src';shutil.copytree(ROOT/'card/src',sources)
    source=sources/'releasepass/card/ReleasePassApplet.java'
    marker='// PIN_RESET_AFTER_COMMIT' if committed else '// PIN_RESET_BEFORE_COMMIT'
    text=source.read_text(encoding='utf-8');assert text.count(marker)==1
    source.write_text(text.replace(marker,marker+'\n while(scratch[2559]==0) {}'),encoding='utf-8')
    cap=build(output_dir=tmp_path/'build',source_dir=sources)
    runtime=OracleRuntime(tmp_path/'card',free_port(),cap_path=cap);client=None
    try:
        runtime.start(create=True);client=runtime.client();card=select(client).provision()
        point=card.point;identity=card.info;card.photo(png(1500));card.claim(4);card.sign();profile=card.call(0x30);state=card.state();photo=card.read_photo()
        packet=card.sign_envelope(ticket(card,card.call(0x77,b'654321')))
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(card.call,0x78,packet);time.sleep(1.5)
            assert not future.done()
            runtime._terminate_owned()
            with pytest.raises(RuntimeError):future.result(timeout=20)
        try:client.close()
        except RuntimeError:pass
        client=None;runtime.stop();runtime.start()
        with runtime.client() as resumed:
            card=select(resumed);card.info=identity;card.point=point
            card.pin(b'654321' if committed else b'123456')
            assert card.call(0x30)==profile;assert card.state()==state;assert card.read_photo()==photo;assert card.call(0x11)==point
            if committed:
                proof=card.call(0x78,packet);assert int.from_bytes(proof[:4],'big')==1
    finally:
        if client:
            try:client.close()
            except RuntimeError:pass
        runtime.stop()
