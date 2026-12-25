import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card, sign  # noqa: F401

from app.models.approvals import Approval, ApprovalStatus
from app.models.foundation import AuditEvent
from app.services.audit import read_audit_payload

pytestmark = [
    # The current applet refuses an Admin-chosen PIN (SW 6A80): owners set their own PIN
    # through recovery (test_owner_recovery_native). This path only serves older applets.
    pytest.mark.skip(reason="Admin-chosen PIN reset applies only to pre-recovery applets"),
    pytest.mark.skipif(
        not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Isolated native Oracle opt-in"
    ),
]


def test_admin_recovers_locked_native_card_preserving_identity_and_encrypted_data(native_card):  # noqa: F811
    n = native_card
    api, bridge, call = n["backend"], n["bridge"], n["call"]
    cid = n["card_id"]
    assert call("GET", "/capabilities")["pin_recovery_supported"]
    decision = sign(n)
    profile = call("GET", "/profile")
    photo = call("GET", "/profile/photo")
    storage = call("GET", "/storage")
    point = call("GET", "/session")["card_id"]
    for _ in range(3):
        r = bridge.post("/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"})
        assert r.status_code >= 400
    assert (
        bridge.post("/verify-pin", headers=n["owner_bridge"], json={"pin": "123456"}).status_code
        >= 400
    )
    call("POST", "/disconnect")
    path = f"/oracle/cards/{cid}/pin-resets"
    assert (
        api.post(
            path,
            headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
            json={"reason": "Forgot PIN"},
        ).status_code
        == 403
    )
    admin = n["admin"] | {"Idempotency-Key": str(uuid4())}
    result = api.post(path, headers=admin, json={"reason": "Owner forgot PIN and locked card"})
    assert result.status_code == 200, result.text
    op = result.json()["id"]
    assert (
        api.post(path, headers=admin, json={"reason": "Owner forgot PIN and locked card"}).json()[
            "id"
        ]
        == op
    )
    call("POST", "/connect", headers=n["admin_bridge"], json={"reader": n["transport"].reader_name})
    local = "/card-console/pin-reset"
    assert (
        bridge.post(
            local, headers=n["owner"], json={"operation_id": op, "pin": "654321"}
        ).status_code
        == 403
    )
    result = bridge.post(local, headers=n["admin"], json={"operation_id": op, "pin": "654321"})
    assert result.status_code == 200, result.text
    assert result.json()["reset"]
    # Retry reconciles a lost response even after the local proof cache was discarded.
    again = bridge.post(local, headers=n["admin"], json={"operation_id": op, "pin": "000000"})
    assert again.status_code == 200, again.text

    call("POST", "/disconnect", headers=n["admin_bridge"])
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("GET", "/session")["retries"] == 3
    assert (
        bridge.post("/verify-pin", headers=n["owner_bridge"], json={"pin": "123456"}).status_code
        >= 400
    )
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    assert call("GET", "/profile") == profile
    assert call("GET", "/profile/photo") == photo
    assert call("GET", "/storage")["receipt_count"] == storage["receipt_count"]
    assert call("GET", "/session")["card_id"] == point == cid
    # Approval issued before recovery is invalidated, while on-card receipts are retained.
    with Session(n["engine"]) as db:
        approval = db.get(Approval, decision["approval"]["id"])
        assert approval.status == ApprovalStatus.INVALIDATED
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "card.pin_reset_completed"))
        payload = read_audit_payload(event, api.app.state.settings.audit_key_bytes)
        assert "pin" not in payload and "654321" not in str(payload)
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    assert call("GET", "/profile") == profile


def test_browser_admin_resets_same_card_in_aligned_oracle_frame(native_card, tmp_path):  # noqa: F811
    import json
    import socket
    import subprocess
    import threading
    import time
    from pathlib import Path

    import uvicorn

    n = native_card
    call = n["call"]
    profile = call("GET", "/profile")
    call("POST", "/disconnect")
    result = n["backend"].post(
        f"/oracle/cards/{n['card_id']}/pin-resets",
        headers=n["admin"] | {"Idempotency-Key": str(uuid4())},
        json={"reason": "Forgot PIN browser test"},
    )
    assert result.status_code == 200, result.text
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(n["app"], host="127.0.0.1", port=port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    repo = Path(__file__).resolve().parents[2]
    try:
        completed = subprocess.run(
            [r"D:\DevTools\nodejs\node.exe", str(repo / "tools/test_pin_recovery.cjs")],
            input=json.dumps(
                {
                    "origin": f"http://127.0.0.1:{port}",
                    "operation": result.json()["id"],
                    "token": n["admin"]["Authorization"].removeprefix("Bearer "),
                    "pin": "654321",
                    "screenshot": str(repo / ".runtime/pin-recovery-browser.png"),
                }
            ),
            text=True,
            capture_output=True,
            timeout=60,
            cwd=repo,
        )
        assert completed.returncode == 0, completed.stderr
        # The operation frame no longer owns a duplicate disconnect button.
        # Admin releases the shared connection before handing it to the owner.
        call("POST", "/disconnect", headers=n["admin_bridge"])
        call("POST", "/connect", json={"reader": n["transport"].reader_name})
        assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
        assert call("GET", "/profile") == profile
    finally:
        server.should_exit = True
        thread.join(timeout=10)
