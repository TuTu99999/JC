"""Physical reader lifetime is independent of PIN authorization and page lifetime."""

import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Isolated native Oracle opt-in"
)


def test_native_connection_survives_operations_and_pin_timeout_until_explicit_disconnect(
    native_card,  # noqa: F811
):
    n = native_card
    local, app, owner = n["bridge"], n["app"], n["owner"]
    transport = app.state.bridge["transport"]
    reader = transport.reader
    original_client = n["transport"].client
    assert original_client is not None
    assert local.get("/card-console/connection/status", headers=owner).json()["connected"] is True
    # An unrelated login cannot see or release this user's connected card.
    assert local.get("/card-console/connection/status", headers=n["admin"]).json() == {
        "connected": False
    }
    assert local.post("/card-console/release", headers=n["admin"]).status_code == 200
    assert n["transport"].client is original_client
    # Finishing/hiding a frame ends PIN authorization, leaving the reader connected.
    assert local.post("/card-console/end-operation", headers=owner).status_code == 200
    info = n["call"]("GET", "/session")
    assert info["verified"] is False
    assert info["backend_authenticated"] is False
    assert n["transport"].client is original_client
    assert transport.reader == reader
    # Clicking connect again for this login reuses the handle instead of resetting it.
    n["call"]("POST", "/connect", json={"reader": reader})
    assert n["transport"].client is original_client
    n["call"]("POST", "/verify-pin", json={"pin": "123456"})
    with app.state.card_lock:
        app.state.bridge["verified_until"] = time.monotonic() - 1
    deadline = time.monotonic() + 4
    while app.state.bridge["verified_until"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert app.state.bridge["verified_until"] == 0
    assert n["transport"].client is original_client
    assert n["call"]("GET", "/session")["verified"] is False
    # PIN change invalidates authorization but keeps card identity and physical handle.
    n["call"]("POST", "/change-pin", json={"old_pin": "123456", "new_pin": "654321"})
    assert n["transport"].client is original_client
    assert n["call"]("GET", "/session")["card_id"] == n["card_id"]
    assert n["call"]("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    n["call"]("POST", "/disconnect")
    assert n["transport"].client is None
    assert local.get("/card-console/connection/status", headers=owner).json() == {
        "connected": False
    }


def test_native_abandoned_enrollment_stops_blocking_the_card_after_its_ticket_expires(
    native_card,  # noqa: F811
):
    n = native_card
    app = n["app"]
    state = app.state.bridge
    # Start idle: end the fixture's live PIN authorization, keep the reader.
    assert n["bridge"].post("/card-console/end-operation", headers=n["owner"]).status_code == 200
    assert not app.state.held_by_other("another-login")
    with app.state.card_lock:
        # A tab closed mid-enrollment: the hold must not outlive the 5-minute ticket.
        state["enrollment"] = {"id": "abandoned"}
        state["enrollment_until"] = time.monotonic() + 60
    assert app.state.held_by_other("another-login")
    # The holder's own new login takes the card over at once; another user still waits.
    assert state["user_id"]
    assert not app.state.held_by_other("another-login", state["user_id"])
    assert app.state.held_by_other("another-login", "someone-else")
    with app.state.card_lock:
        state["enrollment_until"] = time.monotonic() - 1
        # Per-card pool bridges have no expiry worker: the hold must lapse on its own.
        assert not app.state.held_by_other("another-login")
        stale = state["card_session"], state["verified_until"]
        state["card_session"], state["verified_until"] = "stale-pin-session", time.monotonic() - 1
        assert not app.state.held_by_other("another-login")
        state["card_session"], state["verified_until"] = stale
    deadline = time.monotonic() + 4
    while state["enrollment"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert state["enrollment"] is None
    assert not app.state.held_by_other("another-login")
    # Only the stale hold is dropped; the owner's reader stays connected.
    assert n["call"]("GET", "/session")["card_id"] == n["card_id"]


def test_native_closed_tab_releases_the_card_but_a_reload_keeps_it(native_card):  # noqa: F811
    n = native_card
    local, app, owner = n["bridge"], n["app"], n["owner"]
    app.state.release_grace = 0.4
    status = lambda: local.get("/card-console/connection/status", headers=owner).json()  # noqa: E731
    assert status()["connected"] is True
    # Reload: pagehide schedules a release, the new page reads status and cancels it.
    assert local.post("/card-console/release-soon", headers=owner).status_code == 200
    assert status()["connected"] is True
    time.sleep(0.8)
    assert status()["connected"] is True
    assert n["transport"].client is not None
    # Closed tab: nothing comes back, so the card is released for other logins.
    assert local.post("/card-console/release-soon", headers=owner).status_code == 200
    deadline = time.monotonic() + 4
    while app.state.bridge["login"] and time.monotonic() < deadline:
        time.sleep(0.05)
    assert app.state.bridge["login"] is None
    assert n["transport"].client is None


def test_native_logout_releases_only_the_owned_reader(native_card):  # noqa: F811
    n = native_card
    response = n["bridge"].post("/card-console/logout", headers=n["owner"])
    assert response.status_code == 200
    assert n["transport"].client is None
    assert n["app"].state.bridge["login"] is None


def test_native_browser_navigation_and_compact_pin_form(native_card):  # noqa: F811
    n = native_card
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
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
        result = subprocess.run(
            [
                shutil.which("node"),
                str(repo / "tools/test_connection_lifecycle.cjs"),
                f"http://127.0.0.1:{port}",
                n["card_id"],
            ],
            env=os.environ
            | {"RELEASEPASS_TEST_OWNER": n["owner"]["Authorization"].removeprefix("Bearer ")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=90,
        )
        assert result.returncode == 0, result.stdout + result.stderr
    finally:
        server.should_exit = True
        worker.join(timeout=10)
