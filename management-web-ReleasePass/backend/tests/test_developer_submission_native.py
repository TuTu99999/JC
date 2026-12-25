"""Real applet/PIN tests on isolated NVM, never a user's existing card."""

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
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

from app.models.accounts import Membership, Role, User
from app.models.releases import ReleaseRequest, RequestStatus
from app.models.submissions import DeveloperSubmission

pytestmark = pytest.mark.skipif(not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native opt-in")


def prepare(n):
    with Session(n["engine"]) as db, db.begin():
        row = db.get_one(ReleaseRequest, n["request_id"])
        row.requester_id = db.get_one(User, row.approver_id).id
        row.approver_id = db.scalar(select(User.id).where(User.username == "deployer"))
        row.status = RequestStatus.DRAFT
        db.add(Membership(project_id=row.project_id, user_id=row.requester_id, role=Role.DEVELOPER))
    response = n["backend"].post(
        f"/release-requests/{n['request_id']}/submission-challenges",
        headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
        json={"revision": 1, "action": "submit"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_native_developer_pin_signs_submission_and_keeps_data_after_restart(native_card):  # noqa: F811
    n = native_card
    before = {path: n["call"]("GET", path) for path in ("/profile", "/profile/photo", "/storage")}
    prepared = prepare(n)
    path = f"/card-console/submissions/{prepared['id']}/sign"
    wrong = n["bridge"].post(path, headers=n["owner"], json={"pin": "654321"})
    assert wrong.status_code == 400, wrong.text
    assert wrong.json()["detail"]["code"] == "PIN_INVALID"
    assert n["call"]("GET", "/session")["retries"] == 2
    with Session(n["engine"]) as db:
        assert db.get_one(ReleaseRequest, n["request_id"]).status == RequestStatus.DRAFT
    # A different account cannot use this Developer's challenge/connection.
    denied = n["bridge"].post(path, headers=n["admin"], json={"pin": "123456"})
    assert denied.status_code == 403, denied.text
    done = n["bridge"].post(path, headers=n["owner"], json={"pin": "123456"})
    assert done.status_code == 200, done.text
    assert done.json() == {"submitted": True}
    current = n["backend"].get(f"/release-requests/{n['request_id']}", headers=n["owner"]).json()
    assert current["status"] == "PENDING_APPROVAL"
    assert current["developer_confirmation"]["card_id"] == n["card_id"]
    assert current["signed_approver_ids"] == []
    n["call"]("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert n["call"]("POST", "/verify-pin", json={"pin": "123456"})["verified"]
    for path, content in before.items():
        assert n["call"]("GET", path) == content
    with Session(n["engine"]) as db:
        assert db.get_one(DeveloperSubmission, prepared["id"]).card_id == n["card_id"]


def test_native_three_wrong_pins_cannot_submit_or_clear_lock_by_restart(native_card):  # noqa: F811
    n = native_card
    prepared = prepare(n)
    path = f"/card-console/submissions/{prepared['id']}/sign"
    for remaining in (2, 1, 0):
        response = n["bridge"].post(path, headers=n["owner"], json={"pin": "654321"})
        assert response.status_code == 400, response.text
        assert n["call"]("GET", "/session")["retries"] == remaining
    n["call"]("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert n["call"]("GET", "/session")["retries"] == 0
    assert n["bridge"].post(path, headers=n["owner"], json={"pin": "123456"}).status_code == 400
    with Session(n["engine"]) as db:
        assert db.get(DeveloperSubmission, prepared["id"]) is None
        assert db.get_one(ReleaseRequest, n["request_id"]).status == RequestStatus.DRAFT


def test_native_developer_frame_keeps_pin_local_and_handles_wrong_pin(native_card):  # noqa: F811
    n = native_card
    prepared = prepare(n)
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
            [
                r"D:\DevTools\nodejs\node.exe",
                str(repo / "tools/test_developer_submission_frame.cjs"),
            ],
            input=json.dumps(
                {
                    "origin": f"http://127.0.0.1:{port}",
                    "operation": prepared["id"],
                    "token": n["owner"]["Authorization"].removeprefix("Bearer "),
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
            assert db.get_one(DeveloperSubmission, prepared["id"]).card_id == n["card_id"]
    finally:
        server.should_exit = True
        worker.join(timeout=10)
