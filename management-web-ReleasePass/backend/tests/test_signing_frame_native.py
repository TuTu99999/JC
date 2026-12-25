"""Browser PIN failures and signing against an isolated native Oracle image."""

import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from uuid import uuid4

import pytest
import uvicorn
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_approvals import approval_setup, signing_body  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

from app.models.approvals import Approval
from app.models.cards import Card

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Isolated native Oracle opt-in"
)


@pytest.mark.parametrize("mode", ["success", "locked"])
def test_signing_frame_keeps_pin_local_and_handles_native_retries(native_card, mode):  # noqa: F811
    n = native_card
    response = n["backend"].post(
        f"/release-requests/{n['request_id']}/signing-challenges",
        headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
        json=signing_body(n["backend"], n["owner"], n["request_id"], n["card_id"]),
    )
    assert response.status_code == 200, response.text
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(n["app"], host="127.0.0.1", port=port, log_level="warning")
    )
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        repo = Path(__file__).resolve().parents[2]
        completed = subprocess.run(
            [r"D:\DevTools\nodejs\node.exe", str(repo / "tools/test_signing_frame.cjs")],
            input=json.dumps(
                {
                    "origin": f"http://127.0.0.1:{port}",
                    "operation": response.json()["id"],
                    "token": n["owner"]["Authorization"].removeprefix("Bearer "),
                    "mode": mode,
                    "width": 390 if mode == "locked" else 1440,
                }
            ),
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=60,
            cwd=repo,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        with Session(n["engine"]) as db:
            approvals = db.scalar(select(func.count()).select_from(Approval))
            card = db.get_one(Card, n["card_id"])
            assert approvals == (1 if mode == "success" else 0)
            # Signing no longer consumes quota; the legacy balance stays zero.
            assert card.quota_balance == "0"
        info = n["call"]("GET", "/session")
        assert info["retries"] == (3 if mode == "success" else 0)
        if mode == "locked":
            n["call"]("POST", "/disconnect")
            n["runtime"].stop()
            n["runtime"].start()
            n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
            assert n["call"]("GET", "/session")["retries"] == 0
            blocked = n["bridge"].post(
                "/verify-pin", headers=n["owner_bridge"], json={"pin": "123456"}
            )
            assert blocked.status_code == 400
            assert blocked.json()["detail"]["code"] == "CARD_BLOCKED"
    finally:
        server.should_exit = True
        worker.join(timeout=10)
