import os
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card, sign  # noqa: F401

from app.models.recovery import RecoverySecret

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native Oracle opt-in"
)


def test_owner_recovers_three_wrong_pin_preserves_data_and_restart(native_card):  # noqa: F811
    n = native_card
    api = n["backend"]
    bridge = n["bridge"]
    call = n["call"]
    cid = n["card_id"]
    sign(n)
    before = {p: call("GET", p) for p in ("/profile", "/profile/photo", "/storage")}
    with Session(n["engine"]) as db:
        initial = db.get_one(RecoverySecret, cid).payload

    def post(path, body, who="owner", idem=None):
        return api.post(path, headers=n[who] | {"Idempotency-Key": idem or str(uuid4())}, json=body)

    for _ in range(3):
        assert (
            bridge.post(
                "/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"}
            ).status_code
            >= 400
        )
    assert call("GET", "/session")["retries"] == 0
    assert api.get(f"/oracle/cards/{cid}/recovery-capability", headers=n["owner"]).json()[
        "supported"
    ]
    response = post(
        f"/oracle/cards/{cid}/pin-recovery-requests", {"reason": "Forgot PIN and card locked"}
    )
    assert response.status_code == 200, response.text
    rr = response.json()
    assert post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {}).status_code == 409
    assert (
        post(
            f"/oracle/pin-recovery-requests/{rr['id']}/decision",
            {"expected_version": 1, "approve": True},
        ).status_code
        == 403
    )
    response = post(
        f"/oracle/pin-recovery-requests/{rr['id']}/decision",
        {"expected_version": 1, "approve": True},
        "admin",
    )
    assert response.status_code == 200, response.text
    assert (
        post(
            f"/oracle/cards/{cid}/pin-resets", {"reason": "Admin cannot choose owner PIN"}, "admin"
        ).status_code
        == 403
    )
    opened = post(f"/oracle/pin-recovery-requests/{rr['id']}/open", {})
    assert opened.status_code == 200, opened.text
    op = opened.json()["id"]
    assert api.get(f"/oracle/pin-resets/{op}", headers=n["admin"]).status_code == 403
    response = bridge.post(
        "/card-console/pin-reset",
        headers=n["owner"],
        json={"operation_id": op, "pin": "654321", "restart": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["reset"]
    assert call("GET", "/session")["retries"] == 3
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    for p in before:
        now = call("GET", p)
        if p == "/storage":
            assert now["receipt_count"] == before[p]["receipt_count"]
        else:
            assert now == before[p]
    with Session(n["engine"]) as db:
        row = db.get_one(RecoverySecret, cid)
        assert row.version == 1 and row.payload != initial
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert (
        bridge.post("/verify-pin", headers=n["owner_bridge"], json={"pin": "123456"}).status_code
        >= 400
    )
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    assert call("GET", "/profile") == before["/profile"]
    assert call("GET", "/profile/photo") == before["/profile/photo"]
    assert (
        api.get("/oracle/pin-recovery-requests", headers=n["owner"]).json()["items"][0]["status"]
        == "COMPLETED"
    )


def test_recovery_reconciles_lost_ack_after_vm_restart_and_rotates_again(native_card, monkeypatch):  # noqa: F811
    import httpx

    from app.models.oracle import OracleCard
    from app.services.oracle_crypto import unseal

    n = native_card
    api = n["backend"]
    bridge = n["bridge"]
    call = n["call"]
    cid = n["card_id"]
    profile = call("GET", "/profile")
    photo = call("GET", "/profile/photo")

    def authorized_operation():
        r = api.post(
            f"/oracle/cards/{cid}/pin-recovery-requests",
            headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
            json={"reason": "Forgot current PIN"},
        )
        assert r.status_code == 200, r.text
        rid = r.json()["id"]
        r = api.post(
            f"/oracle/pin-recovery-requests/{rid}/decision",
            headers=n["admin"] | {"Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "approve": True},
        )
        assert r.status_code == 200, r.text
        r = api.post(
            f"/oracle/pin-recovery-requests/{rid}/open",
            headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
            json={},
        )
        assert r.status_code == 200, r.text
        return r.json()["id"]

    op = authorized_operation()
    original = api.request
    blocked = [False]

    def drop_once(method, url, *args, **kwargs):
        if method == "POST" and str(url).endswith(f"/pin-resets/{op}/complete") and not blocked[0]:
            blocked[0] = True
            return httpx.Response(
                503, json={"error": {"code": "BACKEND_UNAVAILABLE", "message": "Injected outage"}}
            )
        return original(method, url, *args, **kwargs)

    monkeypatch.setattr(api, "request", drop_once)
    r = bridge.post(
        "/card-console/pin-reset",
        headers=n["owner"],
        json={"operation_id": op, "pin": "654321", "restart": True},
    )
    assert r.status_code >= 400 and blocked[0]
    with Session(n["engine"]) as db:
        secret = db.get_one(RecoverySecret, cid)
        assert secret.version == 0
        payload = unseal(api.app.state.settings, "recovery-secret", cid, secret.payload)
        assert payload["current"] != payload["pending"]
        assert db.get_one(OracleCard, cid).pin_generation == 0
    # Lose all bridge recovery cache and the VM's transient nonce/new PIN.
    n["app"].state.recovery_pending.clear()
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    r = bridge.post(
        "/card-console/pin-reset", headers=n["owner"], json={"operation_id": op, "pin": "000000"}
    )
    assert r.status_code == 200, r.text
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    op2 = authorized_operation()
    r = bridge.post(
        "/card-console/pin-reset",
        headers=n["owner"],
        json={"operation_id": op2, "pin": "987654", "restart": True},
    )
    assert r.status_code == 200, r.text
    assert call("POST", "/verify-pin", json={"pin": "987654"})["verified"]
    assert call("GET", "/profile") == profile and call("GET", "/profile/photo") == photo
    with Session(n["engine"]) as db:
        secret = db.get_one(RecoverySecret, cid)
        assert secret.version == 2
        assert "pending" not in unseal(
            api.app.state.settings, "recovery-secret", cid, secret.payload
        )
