from time import time

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_accounts import client, sign_in  # noqa: F401
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import Membership, Project, Role, User
from app.models.cards import Card, CardKey, CardStatus, Enrollment
from app.models.recovery import RecoveryRequest


def test_overview_is_admin_only_and_returns_bounded_metadata(client):  # noqa: F811
    assert client.get("/admin/overview").status_code == 401
    headers = sign_in(client, "developer")
    assert client.get("/admin/overview", headers=headers).status_code == 403
    admin = sign_in(client, "admin")
    for i in range(7):
        response = client.post("/projects", headers=admin, json={"name": f"Overview {i}"})
        assert response.status_code == 200
    response = client.get("/admin/overview", headers=admin)
    assert response.status_code == 200
    result = response.json()
    assert result["users"] == result["active_users"] == 2
    assert result["projects"] == 7
    assert result["active_cards"] == result["warning_cards"] == 0
    assert len(result["recent_activity"]) == 5
    assert all("payload" not in event for event in result["recent_activity"])
    assert all(event["actor_username"] == "admin" for event in result["recent_activity"])
    assert result["warning_before"] - result["checked_at"] == 14 * 86400


def test_overview_counts_people_once_and_checks_only_current_active_card_keys(approval_setup):  # noqa: F811
    browser, engine, _, card_id, _ = approval_setup
    now = int(time())
    with Session(engine) as db, db.begin():
        card = db.get(Card, card_id)
        old = db.get(CardKey, (card_id, 1))
        card.pin_expires_at = now + 60 * 86400
        old.expires_at = now - 1
        card.key_version = 2
        db.add(
            CardKey(
                card_id=card_id,
                key_version=2,
                public_key_hex="04" + "ab" * 64,
                fingerprint="ab" * 32,
                valid_from=now,
                expires_at=now + 60 * 86400,
            )
        )
        project = Project(name="Other membership")
        db.add(project)
        db.flush()
        missing = db.scalar(select(User).where(User.username == "deployer"))
        db.add(Membership(project_id=project.id, user_id=missing.id, role=Role.APPROVER))
        db.add(
            Card(
                owner_id=missing.id,
                status=CardStatus.REVOKED,
                key_validity_days=365,
                pin_validity_days=180,
                pin_changed_at=now - 100,
                pin_expires_at=now - 1,
            )
        )
    headers = auth(browser, "admin", "overview")
    result = browser.get("/admin/overview", headers=headers).json()
    assert result["active_cards"] == 1
    assert result["warning_cards"] == 0  # an expired historical key and a revoked card are ignored
    # Counted once per person, not per membership; a revoked card does not count.
    assert result["without_card"]["usernames"].count("deployer") == 1
    with Session(engine) as db, db.begin():
        db.get(Card, card_id).pin_expires_at = now + 86400
        db.get(CardKey, (card_id, 2)).expires_at = now - 1
    result = browser.get("/admin/overview", headers=headers).json()
    assert result["warning_cards"] == result["pin_warnings"] == result["key_warnings"] == 1


def test_overview_lists_admin_work_items(approval_setup):  # noqa: F811
    browser, engine, _, card_id, _ = approval_setup
    now = int(time())
    with Session(engine) as db, db.begin():
        card = db.get_one(Card, card_id)
        owner = db.get_one(User, card.owner_id)
        owner_id, owner_name = owner.id, owner.username
        db.add_all(
            [
                User(username="no_role", password_hash="x"),
                User(username="old_admin", password_hash="x", is_admin=True),
                RecoveryRequest(
                    card_id=card_id,
                    owner_id=owner_id,
                    reason="Forgot",
                    created_at=now,
                    expires_at=now + 3600,
                ),
                RecoveryRequest(
                    card_id=card_id,
                    owner_id=owner_id,
                    reason="Rejected",
                    status="REJECTED",
                    created_at=now - 7200,
                    expires_at=now + 3600,
                ),
                Enrollment(
                    user_id=owner_id,
                    admin_id=owner_id,
                    card_id=card_id,
                    nonce="00" * 32,
                    expires_at=now,
                    completed_at=now - 60,
                    key_validity_days=365,
                    pin_validity_days=90,
                ),
            ]
        )
    result = browser.get("/admin/overview", headers=auth(browser, "admin", "work")).json()
    assert result["pending_recovery"] == 1  # decided requests are not work
    assert result["recovery_requests"][0]["card_id"] == card_id
    assert result["recovery_requests"][0]["owner_username"] == owner_name
    # Admins never need a role; only active non-admin accounts are listed.
    assert result["without_role"]["usernames"] == ["no_role"]
    assert owner_name not in result["without_card"]["usernames"]
    [issued] = result["self_issued"]
    assert issued["card_id"] == card_id and issued["owner_username"] == owner_name
    assert result["deployments"] == []


def test_overview_filters_routine_activity_before_limiting_and_keeps_full_audit(client):  # noqa: F811
    headers = sign_in(client, "admin")
    for i in range(6):
        response = client.post("/projects", headers=headers, json={"name": f"Real {i}"})
        assert response.status_code == 200
    # A burst of routine events must not crowd out older administrative activity.
    for _ in range(9):
        assert client.post("/auth/logout", headers=sign_in(client, "developer")).status_code == 204
    result = client.get("/admin/overview", headers=headers).json()
    assert len(result["recent_activity"]) == 5
    assert all(event["action"] == "project.create" for event in result["recent_activity"])
    assert all(event["actor_username"] == "admin" for event in result["recent_activity"])
    # Filtering is read-only and applies only to the overview, not the audit trail.
    audit = client.get("/audit-events", headers=headers).json()
    assert any(event["action"] == "auth.login" for event in audit)
    assert any(event["action"] == "auth.logout" for event in audit)


def test_overview_includes_admin_issued_cards_but_not_unfinished_or_revoked(approval_setup):  # noqa: F811
    browser, engine, _, card_id, _ = approval_setup
    now = int(time())
    with Session(engine) as db, db.begin():
        card = db.get_one(Card, card_id)
        admin = db.scalar(select(User).where(User.username == "admin"))
        db.add(Enrollment(
            user_id=card.owner_id, admin_id=admin.id, card_id=card_id,
            nonce="ab" * 32, expires_at=now, completed_at=now - 60,
            key_validity_days=365, pin_validity_days=90,
        ))
        db.add(Enrollment(
            user_id=card.owner_id, admin_id=admin.id, card_id="unfinished",
            nonce="cd" * 32, expires_at=now + 300,
            key_validity_days=365, pin_validity_days=90,
        ))
    headers = auth(browser, "admin", "recent-cards")
    result = browser.get("/admin/overview", headers=headers).json()
    assert [item["card_id"] for item in result["self_issued"]] == [card_id]
    with Session(engine) as db, db.begin():
        db.get_one(Card, card_id).status = CardStatus.REVOKED
    result = browser.get("/admin/overview", headers=headers).json()
    assert result["self_issued"] == []
