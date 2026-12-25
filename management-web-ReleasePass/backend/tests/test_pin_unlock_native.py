import concurrent.futures
import os
import shutil
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card, sign  # noqa: F401

from app.models.cards import Card
from app.models.oracle import OracleCard
from app.models.recovery import RecoverySecret

pytestmark = pytest.mark.skipif(not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native opt-in")


def test_retry_unlock_preserves_old_pin_records_keys_custody_and_restart(native_card):  # noqa: F811
    n = native_card
    api, bridge, cid = n["backend"], n["bridge"], n["card_id"]
    call = n["call"]
    sign(n)
    before = {p: call("GET", p) for p in ("/profile", "/profile/photo", "/storage")}
    with Session(n["engine"]) as db:
        native = db.get_one(OracleCard, cid)
        assert native.pin_unlock_supported
        card = db.get_one(Card, cid)
        dates = (card.pin_changed_at, card.pin_expires_at)
        secret = db.get_one(RecoverySecret, cid).payload
    for _ in range(3):
        assert bridge.post(
            "/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"}
        ).is_error
    assert call("GET", "/session")["retries"] == 0

    def post(url, body, who="owner"):
        return api.post(url, headers=n[who] | {"Idempotency-Key": str(uuid4())}, json=body)

    rr = post(
        f"/oracle/cards/{cid}/pin-recovery-requests",
        {
            "purpose": "PIN_UNLOCK",
            "reason": "I remember my old PIN",
        },
    ).json()
    assert rr["purpose"] == "PIN_UNLOCK"
    response = post(
        f"/oracle/pin-recovery-requests/{rr['id']}/decision",
        {
            "approve": True,
            "expected_version": 1,
        },
        "admin",
    )
    assert response.status_code == 200, response.text
    op = post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {}).json()["id"]
    for _ in range(2):
        response = bridge.post(
            "/card-console/pin-unlock", headers=n["owner"], json={"operation_id": op}
        )
        assert response.status_code == 200, response.text
        assert response.json()["pin_unchanged"]
        assert response.json()["pin_retries_remaining"] == 3
    assert call("POST", "/verify-pin", json={"pin": "123456"})["verified"]
    for p in before:
        assert call("GET", p) == before[p]
    with Session(n["engine"]) as db:
        card = db.get_one(Card, cid)
        assert (card.pin_changed_at, card.pin_expires_at) == dates
        assert db.get_one(OracleCard, cid).pin_generation == 0
        assert db.get_one(RecoverySecret, cid).payload == secret
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("POST", "/verify-pin", json={"pin": "123456"})["verified"]
    assert call("GET", "/profile") == before["/profile"]
    assert call("GET", "/profile/photo") == before["/profile/photo"]
    for _ in range(3):
        assert bridge.post(
            "/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"}
        ).is_error
    # A receipt replay acknowledges the old operation, never grants three more attempts.
    response = bridge.post(
        "/card-console/pin-unlock", headers=n["owner"], json={"operation_id": op}
    )
    assert response.status_code == 200, response.text
    assert response.json()["unlocked"] is False
    assert call("GET", "/session")["retries"] == 0


@pytest.mark.parametrize("point", ["PIN_UNLOCK_AFTER_STAGE", "PIN_UNLOCK_AFTER_RETRY_RESET"])
def test_unlock_powercut_keeps_old_pin_and_records(request, monkeypatch, point):
    root = Path(os.environ["RELEASEPASS_CARD_ROOT"])
    from scripts.build_card import build

    with tempfile.TemporaryDirectory(prefix="unlock-cut-", dir=root / "build") as folder:
        target = Path(folder)
        sources = target / "src"
        shutil.copytree(root / "card/src", sources)
        source = sources / "releasepass/card/CardPinUnlock.java"
        code = source.read_text(encoding="utf-8")
        code = code.replace("private byte phase;", "private byte phase; private boolean paused;")
        marker = "// " + point
        assert code.count(marker) == 1
        code = code.replace(marker, marker + "\n if(!paused){paused=true;while(work[2559]==0){}}")
        source.write_text(code, encoding="utf-8")
        cap = build(output_dir=target / "cap", source_dir=sources)
        monkeypatch.setenv("RELEASEPASS_TEST_CAP", str(cap))
        n = request.getfixturevalue("native_card")
        api, bridge, cid = n["backend"], n["bridge"], n["card_id"]
        call = n["call"]
        before = {p: call("GET", p) for p in ("/profile", "/profile/photo")}
        for _ in range(3):
            bridge.post("/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"})

        def post(url, body, who="owner"):
            return api.post(url, headers=n[who] | {"Idempotency-Key": str(uuid4())}, json=body)

        rr = post(
            f"/oracle/cards/{cid}/pin-recovery-requests",
            {
                "purpose": "PIN_UNLOCK",
                "reason": "Power loss recovery test",
            },
        ).json()
        assert (
            post(
                f"/oracle/pin-recovery-requests/{rr['id']}/decision",
                {
                    "expected_version": 1,
                    "approve": True,
                },
                "admin",
            ).status_code
            == 200
        )
        op = post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {}).json()["id"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                bridge.post,
                "/card-console/pin-unlock",
                headers=n["owner"],
                json={"operation_id": op},
            )
            time.sleep(1.5)
            assert not future.done()
            n["runtime"]._terminate_owned()
            with pytest.raises((RuntimeError, ValueError)):
                future.result(timeout=30)
        stale = n["transport"].client
        if stale:
            try:
                stale.close()
            except RuntimeError:
                pass
            n["transport"].client = None
        n["app"].state.close_card()
        n["runtime"].stop()
        n["runtime"].start()
        call("POST", "/connect", json={"reader": n["transport"].reader_name})
        assert bridge.post(
            "/verify-pin", headers=n["owner_bridge"], json={"pin": "123456"}
        ).is_error
        response = bridge.post(
            "/card-console/pin-unlock", headers=n["owner"], json={"operation_id": op}
        )
        assert response.status_code == 200, response.text
        assert response.json()["pin_unchanged"]
        assert call("POST", "/verify-pin", json={"pin": "123456"})["verified"]
        for p in before:
            assert call("GET", p) == before[p]
