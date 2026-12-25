import base64
import os
from hashlib import sha256
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

from app.models.cards import Card, Profile

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"),
    reason="Set RELEASEPASS_CARD_ROOT for isolated Oracle",
)


def test_admin_enrollment_photo_owner_email_and_pin_consented_edits_survive_restart(request):
    native = request.getfixturevalue("native_card")
    call, bridge = native["call"], native["bridge"]
    admin = native["admin_bridge"]
    owner = native["owner_bridge"]
    reader = native["transport"].reader_name
    initial = call("GET", "/profile")["profile"]
    from app.card_wire import card_v3

    payload = card_v3.profile(initial | {"display_name": "Forged through direct grant API"})
    forged = native["backend"].post(
        f"/oracle/cards/{native['card_id']}/operation-grants",
        headers=native["owner"] | {"X-Card-Session": native["app"].state.bridge["card_session"]},
        json={
            "operation": 0x31,
            "key_version": 1,
            "nonce_hex": "aa" * 32,
            "payload_hex": payload.hex(),
            "payload_sha256": sha256(payload).hexdigest(),
        },
    )
    assert forged.status_code == 403
    assert (
        base64.b64decode(call("GET", "/profile/photo")["image_base64"]) == native["initial_photo"]
    )
    assert (
        bridge.post(
            "/profile", headers=owner, json={"display_name": "Owner forged", "email": ""}
        ).status_code
        == 403
    )
    assert (
        bridge.post(
            "/profile/photo",
            headers=owner,
            json={
                "mime_type": "image/png",
                "image_base64": base64.b64encode(native["initial_photo"]).decode(),
            },
        ).status_code
        == 403
    )
    call("POST", "/profile", json={"email": "owner@example.test"})
    call("POST", "/profile/sync")
    call("POST", "/disconnect")
    call("POST", "/connect", headers=admin, json={"reader": reader})
    wrong = bridge.post("/admin/profile/read", headers=admin, json={"pin": "000000"})
    assert wrong.status_code == 400 and wrong.json()["detail"]["retries"] == 2
    call("POST", "/connect", headers=admin, json={"reader": reader})
    read = call("POST", "/admin/profile/read", headers=admin, json={"pin": "123456"})
    assert read["profile"]["display_name"] == initial["display_name"]
    assert read["profile"]["email"] == "owner@example.test"
    expected = read["profile"] | {
        "display_name": "Pham Khac Tu - Admin",
        "department": "QA",
        "job_title": "Lead",
    }
    png = BytesIO()
    Image.new("RGB", (5, 5), "blue").save(png, format="PNG")
    new_photo = png.getvalue()
    body = {
        "card_id": native["card_id"],
        "pin": "123456",
        "profile": expected,
        "photo": {"mime_type": "image/png", "image_base64": base64.b64encode(new_photo).decode()},
        "expected_version": read["profile_version"],
        "reason": "Cập nhật đơn vị/chức vụ",
    }
    call("POST", "/connect", headers=admin, json={"reader": reader})
    invalid = bridge.post("/admin/profile", headers=admin, json=body | {"pin": "000000"})
    assert invalid.status_code == 400
    with Session(native["engine"]) as db:
        profile = db.get_one(Profile, db.get_one(Card, native["card_id"]).owner_id)
        assert profile.display_name == initial["display_name"]
    call("POST", "/connect", headers=admin, json={"reader": reader})
    # Mid-operation the reader stays with Admin; once idle the owner may take it over (below).
    busy = bridge.post("/connect", headers=owner, json={"reader": reader})
    assert busy.status_code == 409 and busy.json()["detail"]["code"] == "READER_BUSY"
    changed = call("POST", "/admin/profile", headers=admin, json=body)
    assert changed["profile"] == expected
    assert base64.b64decode(changed["photo"]["image_base64"]) == new_photo
    call("POST", "/connect", json={"reader": reader})
    call("POST", "/verify-pin", json={"pin": "123456"})
    assert call("GET", "/profile")["profile"] == expected
    assert base64.b64decode(call("GET", "/profile/photo")["image_base64"]) == new_photo
    assert bridge.post("/admin/profile", headers=owner, json=body).status_code == 403
    call("POST", "/disconnect")
    native["runtime"].stop()
    native["runtime"].start()
    call("POST", "/connect", json={"reader": reader})
    call("POST", "/verify-pin", json={"pin": "123456"})
    assert call("GET", "/profile")["profile"] == expected
    assert base64.b64decode(call("GET", "/profile/photo")["image_base64"]) == new_photo
