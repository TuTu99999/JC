from sqlalchemy import select
from sqlalchemy.orm import Session
from test_accounts import client, sign_in  # noqa: F401
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import User
from app.models.cards import Card, CardStatus
from app.models.foundation import AuditEvent, IdempotencyRecord
from app.services.accounts import verify_password
from app.services.audit import read_audit_payload


def test_admin_resets_password_without_reading_it_and_revokes_every_old_session(client, database):  # noqa: F811
    admin = sign_in(client, "admin")
    old = sign_in(client, "developer")
    second = sign_in(client, "developer")
    user_id = client.get("/me", headers=old).json()["id"]
    path = f"/users/{user_id}/reset-password"
    payload = {"new_password": "new-private-password", "reason": "Owner forgot password"}
    assert client.post(path, headers=old, json=payload).status_code == 403
    assert client.post(path, headers=admin, json=payload).status_code == 400
    keyed = admin | {"Idempotency-Key": "reset-owner-password"}
    assert client.post(path, headers=keyed, json=payload).status_code == 204
    assert client.post(path, headers=keyed, json=payload).status_code == 204
    for headers in (old, second):
        assert client.get("/me", headers=headers).status_code == 401
    assert (
        client.post(
            "/auth/login", json={"username": "developer", "password": "test-password"}
        ).status_code
        == 401
    )
    new = client.post(
        "/auth/login", json={"username": "developer", "password": payload["new_password"]}
    )
    assert new.status_code == 200
    detail = client.get(f"/users/{user_id}", headers=admin).json()
    assert "password" not in detail and "password_hash" not in detail and "pin" not in detail
    with Session(database[1]) as db:
        user = db.get(User, user_id)
        assert user.password_hash != payload["new_password"]
        assert verify_password(user.password_hash, payload["new_password"])
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "user.password_reset")
        ).all()
        assert len(events) == 1
        assert read_audit_payload(events[0], database[0].audit_key_bytes) == {
            "reason": payload["reason"]
        }
        for record in db.scalars(select(IdempotencyRecord)):
            assert payload["new_password"].encode() not in record.encrypted_response
    admin_id = client.get("/me", headers=admin).json()["id"]
    assert (
        client.post(
            f"/users/{admin_id}/reset-password",
            headers=admin | {"Idempotency-Key": "reset-self-denied"},
            json=payload,
        ).status_code
        == 409
    )


def test_archive_keeps_history_revokes_card_and_cannot_be_reactivated(approval_setup):  # noqa: F811
    browser, engine, _, card_id, request_id = approval_setup
    admin = auth(browser, "admin", "archive-account-1")
    owner = auth(browser, "approver", "owner-login-1")
    user_id = browser.get("/me", headers=owner).json()["id"]
    path = f"/users/{user_id}/archive"
    body = {"username": "approver", "reason": "Employee left project"}
    assert browser.post(path, headers=owner, json=body).status_code == 403
    assert browser.post(path, headers=admin, json=body | {"username": "wrong"}).status_code == 422
    assert browser.post(path, headers=admin, json=body).status_code == 204
    assert browser.post(path, headers=admin, json=body).status_code == 204
    assert browser.get("/me", headers=owner).status_code == 401
    assert user_id not in [item["id"] for item in browser.get("/users", headers=admin).json()]
    assert user_id in [
        item["id"] for item in browser.get("/users?archived=true", headers=admin).json()
    ]
    assert (
        browser.post(f"/users/{user_id}/state", headers=admin, json={"active": True}).status_code
        == 409
    )
    assert (
        browser.post(
            f"/users/{user_id}/reset-password",
            headers=admin,
            json={"new_password": "another-password", "reason": "Owner asks"},
        ).status_code
        == 409
    )
    assert browser.get(f"/release-requests/{request_id}", headers=admin).status_code == 200
    with Session(engine) as db:
        assert db.get(Card, card_id).status == CardStatus.REVOKED
        assert db.get(User, user_id).archived_at is not None
    assert (
        browser.post(
            "/users", headers=admin, json={"username": "approver", "password": "another-password"}
        ).status_code
        == 409
    )
