"""Real Oracle contract for upstream enrollment and owner profile consent."""

import base64
import os
from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image
from test_approvals import approval_setup, auth  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

_png = BytesIO()
Image.new("RGB", (2, 2), "blue").save(_png, format="PNG")
PNG = _png.getvalue()
pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native Oracle opt-in"
)


@pytest.mark.parametrize("creator", ["admin", "owner"])
def test_owner_can_only_apply_server_staged_change_and_replay_is_closed(native_card, creator):  # noqa: F811
    n = native_card
    backend = n["backend"]
    created = backend.post(
        f"/cards/{n['card_id']}/profile-changes",
        headers=n[creator] | {"Idempotency-Key": str(uuid4())},
        json={
            "fields": {
                "display_name": "Updated Owner",
                "email": "test@example.test",
                "department": "QA",
                "job_title": "Reviewer",
            }
        },
    )
    assert created.status_code == 200, created.text
    change = created.json()
    other = auth(backend, "deployer", "other-consent-session")
    path = f"/oracle/profile-changes/{change['id']}/prepare"
    assert backend.post(path, headers=other | {"Idempotency-Key": str(uuid4())}).status_code == 403
    # The bridge accepts only the exact server-staged change, never an injected payload.
    forged = n["bridge"].post(
        "/profile/change",
        headers=n["owner_bridge"],
        json={
            "change_id": change["id"],
            "pin": "123456",
            "profile": {"display_name": "forged"},
        },
    )
    assert forged.status_code == 422
    result = n["call"]("POST", "/profile/change", json={"change_id": change["id"], "pin": "123456"})
    assert result["profile"]["display_name"] == "Updated Owner"
    assert (
        backend.get(f"/profile-changes/{change['id']}", headers=n["owner"]).json()["status"]
        == "COMPLETED"
    )
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert (
        backend.post(path, headers=n["owner"] | {"Idempotency-Key": str(uuid4())}).status_code
        == 409
    )
    n["call"]("POST", "/verify-pin", json={"pin": "123456"})
    assert n["call"]("GET", "/profile")["profile"]["department"] == "QA"


@pytest.mark.parametrize("native_card", ["blank"], indirect=True)
def test_standard_web_enrollment_is_reused_by_native_frame(native_card):  # noqa: F811
    n = native_card
    response = n["backend"].post(
        "/cards/enrollments",
        headers=n["admin"],
        json={
            "user_id": n["owner_id"],
            "pin_validity_days": 180,
            "key_validity_days": 365,
        },
    )
    assert response.status_code == 200, response.text
    enrollment = response.json()
    headers = n["admin"] | {"Idempotency-Key": str(uuid4())}
    prefix = f"/oracle/cards/enrollments/{enrollment['id']}"
    assert n["backend"].post(prefix + "/prepare", headers=headers).status_code == 200
    profile = {
        "display_name": "Web owner",
        "employee_code": "WEB001",
        "email": "",
        "department": "QA",
        "job_title": "",
    }
    assert n["backend"].post(prefix + "/profile", headers=headers, json=profile).status_code == 200
    n["call"](
        "POST", "/connect", headers=n["admin_bridge"], json={"reader": n["transport"].reader_name}
    )
    prepared = n["call"](
        "POST",
        "/enrollments/prepare-existing",
        headers=n["admin_bridge"],
        json={"enrollment_id": enrollment["id"]},
    )
    assert prepared["profile"] == profile
    enrolled = n["call"](
        "POST",
        "/enrollments/personalize",
        headers=n["admin_bridge"],
        json={
            "enrollment_id": enrollment["id"],
            "pin": "123456",
            "profile": profile,
        },
    )
    assert enrolled["id"] == enrollment["card_id"]
    n["call"]("POST", "/disconnect", headers=n["admin_bridge"])
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    n["call"]("POST", "/verify-pin", json={"pin": "123456"})
    assert n["call"]("GET", "/profile")["profile"] == profile


@pytest.mark.parametrize("native_card", ["blank"], indirect=True)
def test_new_owner_issues_own_card_with_own_pin_and_survives_restart(native_card):  # noqa: F811
    from sqlalchemy import update
    from sqlalchemy.orm import Session

    from app.models.accounts import User

    n = native_card
    with Session(n["engine"]) as db, db.begin():
        db.execute(
            update(User).where(User.id == n["owner_id"]).values(card_activation_required=True)
        )
    owner = n["owner"]
    response = n["backend"].post(
        "/cards/enrollments",
        headers=owner,
        json={"user_id": n["owner_id"], "pin_validity_days": 365, "key_validity_days": 365},
    )
    assert response.status_code == 200, response.text
    enrollment = response.json()
    prefix = f"/oracle/cards/enrollments/{enrollment['id']}"
    headers = owner | {"Idempotency-Key": str(uuid4())}
    assert n["backend"].post(prefix + "/prepare", headers=headers).status_code == 200
    profile = {
        "display_name": "Self owner",
        "employee_code": "SELF01",
        "email": "",
        "department": "QA",
        "job_title": "",
    }
    photo = {"mime_type": "image/png", "image_base64": base64.b64encode(PNG).decode()}
    staged = n["backend"].post(
        prefix + "/profile", headers=headers, json=profile | {"photo": photo}
    )
    assert staged.status_code == 200, staged.text
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    prepared = n["call"](
        "POST", "/enrollments/prepare-existing", json={"enrollment_id": enrollment["id"]}
    )
    # The owner types their own PIN: no 111111 bootstrap.
    assert prepared["profile"] == profile and prepared["initial_pin_required"] is False
    enrolled = n["call"](
        "POST",
        "/enrollments/personalize",
        json={
            "enrollment_id": enrollment["id"],
            "pin": "482913",
            "profile": profile,
            "photo": photo,
        },
    )
    assert enrolled["id"] == enrollment["card_id"] and enrolled["owner_id"] == n["owner_id"]
    assert enrolled["photo_stored"] is True, enrolled
    me = n["backend"].get("/me", headers=owner).json()
    assert me["card_activation_required"] is False
    # Restart the simulator: profile and the owner's PIN persist in the card's EEPROM image.
    n["call"]("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    n["call"]("POST", "/connect", json={"reader": n["transport"].reader_name})
    assert n["call"]("POST", "/verify-pin", json={"pin": "482913"})["verified"]
    assert n["call"]("GET", "/profile")["profile"] == profile
    assert base64.b64decode(n["call"]("GET", "/profile/photo")["image_base64"]) == PNG
