"""Reject invalid form data through HTTP and at the profile persistence boundary."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.errors import ApiError
from app.models.accounts import User
from app.models.cards import Card, Profile, ProfileChange
from app.models.releases import ReleaseRequest
from app.services.card_profiles import store_profile


def test_invalid_form_data_reports_the_exact_field_and_does_not_write(approval_setup):  # noqa: F811
    api, engine, _, cid, rid = approval_setup
    admin = auth(api, "admin", "form-validation")
    owner = auth(api, "approver", "form-owner")
    with Session(engine) as db:
        project = db.get_one(ReleaseRequest, rid).project_id
        user_count = db.scalar(select(func.count()).select_from(User))
        changes = db.scalar(select(func.count()).select_from(ProfileChange))
    cases = [
        ("POST", "/users", {"username": "   ", "password": "long-password"}, "username"),
        (
            "POST",
            "/users",
            {"username": "name with space", "password": "long-password"},
            "username",
        ),
        ("POST", "/users", {"username": "valid", "password": "short"}, "password"),
        ("POST", "/users", {"username": "valid", "password": " " * 10}, "password"),
        ("POST", "/projects", {"name": "   "}, "name"),
        ("POST", "/projects", {"name": "hidden\u200bname"}, "name"),
        ("POST", "/projects", {"name": "x" * 129}, "name"),
        (
            "PUT",
            f"/projects/{project}/apk-policy",
            {"package_name": "not a package", "certificate_sha256": "aa" * 32},
            "package_name",
        ),
        (
            "PUT",
            f"/projects/{project}/apk-policy",
            {"package_name": "com.example.app", "certificate_sha256": "bad"},
            "certificate_sha256",
        ),
        ("POST", f"/cards/{cid}/pin-policy", {"pin_validity_days": 0}, "pin_validity_days"),
        ("POST", f"/cards/{cid}/pin-policy", {"pin_validity_days": 366}, "pin_validity_days"),
        ("POST", f"/cards/{cid}/pin-policy", {"pin_validity_days": 1.5}, "pin_validity_days"),
        ("POST", f"/cards/{cid}/pin-policy", {"pin_validity_days": True}, "pin_validity_days"),
    ]
    valid_fields = dict(
        display_name="Phạm Khắc Tú",
        department="QA",
        job_title="Người duyệt",
        email="tu@example.test",
    )
    for name, value in [
        ("email", "not-email"),
        ("email", "a..b@example.test"),
        ("display_name", "  "),
        ("display_name", "a\x00b"),
        ("display_name", "ấ" * 43),
        ("department", "ấ" * 43),
        ("job_title", "a\u200bb"),
    ]:
        cases.append(
            (
                "POST",
                f"/cards/{cid}/profile-changes",
                {"fields": valid_fields | {name: value}},
                name,
            )
        )
    for method, path, body, field in cases:
        response = api.request(
            method, path, headers=admin | {"Idempotency-Key": str(uuid4())}, json=body
        )
        assert response.status_code == 422, (path, response.text)
        errors = response.json()["error"]["field_errors"]
        assert any(
            issue["field"].split(".")[-1] == field and issue["message"] for issue in errors
        ), response.text
        assert "input" not in response.json()["error"]
    short = api.post(
        "/users",
        headers=admin | {"Idempotency-Key": str(uuid4())},
        json={"username": "valid", "password": "short"},
    ).json()["error"]["field_errors"]
    assert {"field": "password", "message": "Nhập ít nhất 10 ký tự."} in short
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(User)) == user_count
        assert db.scalar(select(func.count()).select_from(ProfileChange)) == changes
    for caller in (admin, owner):
        response = api.get(f"/cards/{cid}/profile", headers=caller)
        assert response.status_code == 200, response.text
    outsider = auth(api, "developer", "form-outsider")
    assert api.get(f"/cards/{cid}/profile", headers=outsider).status_code == 403


def test_profile_validation_canonicalizes_unicode_and_survives_readback(approval_setup):  # noqa: F811
    api, engine, _, cid, _ = approval_setup
    admin = auth(api, "admin", "profile-normalized")
    fields = dict(
        display_name="  Tu\u0301  ",
        department="  QA  ",
        job_title="  Reviewer  ",
        email="  tu@example.test  ",
    )
    response = api.post(
        f"/cards/{cid}/profile-changes",
        json={"fields": fields},
        headers=admin | {"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["fields"] == dict(
        display_name="Tú", department="QA", job_title="Reviewer", email="tu@example.test"
    )
    reread = api.get(f"/profile-changes/{result['id']}", headers=admin)
    assert reread.json()["fields"] == result["fields"]
    with Session(engine) as db, db.begin():
        uid = db.get_one(Card, cid).owner_id
        profile = dict(
            display_name="Phạm Khắc Tú",
            employee_code="CT070159",
            email="tu@example.test",
            department="QA",
            job_title="Reviewer",
        )
        store_profile(db, uid, profile)
    with Session(engine) as db:
        row = db.get_one(Profile, uid)
        assert (row.display_name, row.employee_code, row.email) == (
            "Phạm Khắc Tú",
            "CT070159",
            "tu@example.test",
        )
        version = row.profile_version
    for name, bad in (("email", "bad"), ("display_name", " "), ("job_title", "ấ" * 43)):
        with Session(engine) as db:
            with pytest.raises(ApiError) as exc:
                store_profile(db, uid, profile | {name: bad})
            assert exc.value.status == 422
    with Session(engine) as db:
        row = db.get_one(Profile, uid)
        assert row.profile_version == version and row.email == "tu@example.test"
