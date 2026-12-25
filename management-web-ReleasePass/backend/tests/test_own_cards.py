import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.cards import Card, CardStatus


def test_personal_card_discovery_does_not_expose_admin_registry(approval_setup):  # noqa: F811
    client, _, _, card_id, _ = approval_setup
    for username in ("admin", "approver", "developer", "deployer"):
        headers = auth(client, username, "own-cards-test")
        response = client.get("/me/cards", headers=headers)
        assert response.status_code == 200
        assert [row["id"] for row in response.json()] == (
            [card_id] if username == "approver" else []
        )
        assert client.get("/cards", headers=headers).status_code == (
            200 if username == "admin" else 403
        )
    assert client.get("/me/cards").status_code == 401


def test_one_active_card_per_owner_is_enforced_by_both_apis_and_database(approval_setup):  # noqa: F811
    client, engine, _, card_id, _ = approval_setup
    admin = auth(client, "admin", "single-active-card")
    with Session(engine) as db:
        original = db.get_one(Card, card_id)
        owner_id = original.owner_id
        duplicate = {
            column.name: getattr(original, column.name)
            for column in Card.__table__.columns
            if column.name != "id"
        }
    body = {"user_id": owner_id, "pin_validity_days": 180, "key_validity_days": 365}
    for path in ("/cards/enrollments", "/oracle/cards/enrollments"):
        response = client.post(path, headers=admin, json=body)
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "INVALID_STATE"
    with Session(engine) as db:
        with pytest.raises(IntegrityError) as conflict:
            db.add(Card(**duplicate))
            db.commit()
        assert "uq_cards_active_owner" in str(conflict.value.orig)
        db.rollback()
    # Retired cards are history, not a second usable card.
    with Session(engine) as db, db.begin():
        db.add(Card(**{**duplicate, "status": CardStatus.REVOKED}))
    with Session(engine) as db:
        assert (
            db.scalar(select(func.count()).select_from(Card).where(Card.owner_id == owner_id)) == 2
        )
        assert (
            db.scalar(
                select(func.count())
                .select_from(Card)
                .where(Card.owner_id == owner_id, Card.status == CardStatus.ACTIVE)
            )
            == 1
        )
