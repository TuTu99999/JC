import os
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

from app.models.accounts import User

pytestmark = pytest.mark.skipif(not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native opt-in")


@pytest.mark.parametrize("native_card", ["blank"], indirect=True)
def test_initial_pin_gates_new_account_until_signed_change_and_survives_restart(native_card):  # noqa: F811
    n = native_card
    api, bridge, call = n["backend"], n["bridge"], n["call"]
    with Session(n["engine"]) as db, db.begin():
        db.get_one(User, n["owner_id"]).card_activation_required = True
    assert api.get("/me", headers=n["owner"]).json()["activation_card_id"] is None
    assert api.get("/projects", headers=n["owner"]).status_code == 403
    call("POST", "/connect", headers=n["admin_bridge"], json={"reader": n["transport"].reader_name})
    enrollment = call(
        "POST", "/enrollments/prepare", headers=n["admin_bridge"], json={"user_id": n["owner_id"]}
    )
    assert enrollment["initial_pin_required"]
    enrolled = call(
        "POST",
        "/enrollments/personalize",
        headers=n["admin_bridge"],
        json={
            "enrollment_id": enrollment["id"],
            "pin": "999999",
            "profile": {
                "display_name": "New owner",
                "employee_code": "NEW001",
                "email": "",
                "department": "",
                "job_title": "",
            },
        },
    )
    cid = enrolled["id"]
    call("POST", "/disconnect", headers=n["admin_bridge"])
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("POST", "/verify-pin", json={"pin": "111111"})["pin_change_required"]
    # Reading a generation-zero signed proof never completes activation.
    assert api.get("/me", headers=n["owner"]).json()["card_activation_required"]
    assert api.get("/projects", headers=n["owner"]).status_code == 403
    wrong = bridge.post(
        "/change-pin", headers=n["owner_bridge"], json={"old_pin": "888888", "new_pin": "654321"}
    )
    assert wrong.status_code >= 400
    assert api.get("/me", headers=n["owner"]).json()["card_activation_required"]
    reused = bridge.post(
        "/change-pin", headers=n["owner_bridge"], json={"old_pin": "111111", "new_pin": "111111"}
    )
    assert reused.status_code >= 400
    # Lock before first activation, then Admin resets on the SAME card.
    for _ in range(3):
        assert (
            bridge.post(
                "/verify-pin", headers=n["owner_bridge"], json={"pin": "888888"}
            ).status_code
            >= 400
        )
    call("POST", "/disconnect")
    recovery = api.post(
        f"/oracle/cards/{cid}/pin-recovery-requests",
        headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
        json={"reason": "Owner locked initial PIN"},
    )
    assert recovery.status_code == 200, recovery.text
    rid = recovery.json()["id"]
    assert (
        api.post(
            f"/oracle/pin-recovery-requests/{rid}/decision",
            headers=n["admin"] | {"Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "approve": True},
        ).status_code
        == 200
    )
    opened = api.post(
        f"/oracle/pin-recovery-requests/{rid}/open",
        headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
        json={},
    )
    assert opened.status_code == 200, opened.text
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    recovered = bridge.post(
        "/card-console/pin-reset",
        headers=n["owner"],
        json={"operation_id": opened.json()["id"], "pin": "654322", "restart": True},
    )
    assert recovered.status_code == 200, recovered.text
    assert not api.get("/me", headers=n["owner"]).json()["card_activation_required"]
    assert call("POST", "/verify-pin", json={"pin": "654322"})["verified"]
    call("POST", "/change-pin", json={"old_pin": "654322", "new_pin": "654321"})
    assert not api.get("/me", headers=n["owner"]).json()["card_activation_required"]
    assert api.get("/projects", headers=n["owner"]).status_code == 200
    notes = api.get("/notifications", headers=n["owner"]).json()["items"]
    assert any(row["title"] == "Thẻ đã kích hoạt" for row in notes)
    assert any(
        row["title"] == "Thẻ đã kích hoạt"
        for row in api.get("/notifications", headers=n["admin"]).json()["items"]
    )
    # A different account cannot mark another user's notice as read.
    note = notes[0]["id"]
    assert api.post(f"/notifications/{note}/read", headers=n["admin"]).status_code == 404
    assert api.post(f"/notifications/{note}/read", headers=n["owner"]).status_code == 204
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    profile = call("GET", "/profile")
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert call("POST", "/verify-pin", json={"pin": "654321"})["verified"]
    assert call("GET", "/profile") == profile
    assert call("GET", "/session")["card_id"] == cid
