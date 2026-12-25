import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import auth, native_card, sign  # noqa: F401

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"),
    reason="Set RELEASEPASS_CARD_ROOT for isolated native Oracle",
)


def test_browser_operates_native_card_and_changed_pin_profile_survive_restart(
    request,
    tmp_path,
):
    native = request.getfixturevalue("native_card")
    native["call"]("POST", "/disconnect")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            native["app"], host="127.0.0.1", port=port, log_level="warning", lifespan="off"
        )
    )
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        repo = Path(__file__).resolve().parents[2]
        from io import BytesIO

        from PIL import Image

        photo = BytesIO()
        Image.new("RGB", (4, 4), "blue").save(photo, format="PNG")
        photo_path = tmp_path / "admin-photo.png"
        photo_path.write_bytes(photo.getvalue())
        result = subprocess.run(
            [
                shutil.which("node"),
                str(repo / "tools/test_card_console.cjs"),
                f"http://127.0.0.1:{port}",
                str(tmp_path / "console.png"),
                str(photo_path),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            encoding="utf-8",
        )
        assert result.returncode == 0, result.stdout + result.stderr
        native["runtime"].stop()
        native["runtime"].start()
        call = native["call"]
        call("POST", "/connect", json={"reader": native["transport"].reader_name})
        assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
        profile = call("GET", "/profile")["profile"]
        assert profile["display_name"] == "Pham Khac Tu - Admin UI"
        assert profile["email"] == "console-test@example.test"
        call("POST", "/disconnect")
        # The console bridge is actually serving its own same-origin assets.
        assert httpx.get(f"http://127.0.0.1:{port}/card-console").status_code == 200
    finally:
        server.should_exit = True
        worker.join(timeout=10)


def test_console_creates_challenge_in_its_session_and_real_card_signature_is_accepted(
    request,
):
    native = request.getfixturevalue("native_card")
    native["call"]("POST", "/disconnect")
    client = native["bridge"]
    login = client.post("/card-console/login", json={"username": "approver", "password": "test"})
    assert login.status_code == 200
    headers = {"Authorization": "Bearer " + login.json()["token"]}

    def operation(action, body):
        result = client.post("/card-console/bridge/" + action, headers=headers, json=body)
        assert result.status_code == 200, result.text
        return result.json()["result"]

    operation("connect", {"reader": native["transport"].reader_name})
    operation("verify-pin", {"pin": "123456"})
    details = client.get("/card-console/requests/" + native["request_id"], headers=headers)
    assert details.status_code == 200, details.text
    data = details.json()
    body = {
        "request_id": native["request_id"],
        "revision": data["release"]["revision"],
        "comparison_version": data["comparison"]["comparison_version"],
        "comparison_ack": False,
    }
    assert (
        client.post("/card-console/signing/prepare", headers=headers, json=body).status_code == 422
    )
    body["comparison_ack"] = True
    prepared = client.post("/card-console/signing/prepare", headers=headers, json=body)
    assert prepared.status_code == 200, prepared.text
    result = operation(
        "decisions/sign", {"challenge_id": prepared.json()["challenge"]["id"], "pin": "123456"}
    )
    assert result["backend_accepted"] and result["approval"]["status"] == "ISSUED"
    cancel = client.post(
        "/card-console/revocation/prepare",
        headers=headers,
        json={"approval_id": result["approval"]["id"], "reason": "Console cancellation test"},
    )
    assert cancel.status_code == 200, cancel.text
    revoked = operation(
        "decisions/sign", {"challenge_id": cancel.json()["challenge"]["id"], "pin": "123456"}
    )
    assert revoked["backend_accepted"]
    approvals = (
        native["backend"]
        .get("/release-requests/" + native["request_id"] + "/approvals", headers=headers)
        .json()
    )
    assert approvals[0]["status"] == "REVOKED"
    assert client.post("/card-console/logout", headers=headers).status_code == 200


def test_approver_buttons_run_verified_native_bundle_and_refuse_repeat(request, tmp_path):
    import copy

    from sqlalchemy.orm import Session

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.oracle_runner import run

    from app.models.inventory import Artifact, Device
    from app.models.releases import ReleaseRequest

    native = request.getfixturevalue("native_card")
    backend = native["backend"]
    with Session(native["engine"]) as db, db.begin():
        release = db.get_one(ReleaseRequest, native["request_id"])
        db.get_one(Artifact, release.artifact_id).size = len(b"test apk")
        runner_id = db.get_one(Device, release.device_id).runner_id
    approval = sign(native)["approval"]
    operator = auth(backend, "deployer", "console-operator-prepare")
    prepared = backend.post(
        "/deployments/prepare",
        headers=operator,
        json={"approval_id": approval["id"], "runner_id": runner_id},
    )
    assert prepared.status_code == 200, prepared.text
    job_id = prepared.json()["id"]
    bundle = backend.get(
        f"/runner/jobs/{job_id}/bundle", headers={"X-Runner-Token": "test-runner"}
    ).json()
    expected = copy.deepcopy(bundle)

    class AndroidStub:
        def __init__(self, serial, work):
            self.installed = False

        def observe(self, package):
            return (
                {"sha256": expected["artifact_sha256"], "version_code": expected["version_code"]}
                if self.installed
                else None
            )

        def install(self, path, rollback):
            self.installed = True

    native["app"].state.console_runner = lambda job, token: run(
        backend, job["id"], "test-runner", token, tmp_path / "runner", AndroidStub
    )
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            native["app"], host="127.0.0.1", port=port, log_level="warning", lifespan="off"
        )
    )
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        repo = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [
                shutil.which("node"),
                str(repo / "tools/test_operator_console.cjs"),
                f"http://127.0.0.1:{port}",
                job_id,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=90,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert (
            backend.get("/deployments/" + job_id, headers=operator).json()["status"] == "SUCCEEDED"
        )
    finally:
        server.should_exit = True
        worker.join(timeout=10)
