from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from test_accounts import client, sign_in  # noqa: F401

from app.models.accounts import User
from app.services.notifications import notify


def test_new_account_requires_activation_and_private_paged_notices(client: TestClient, database):  # noqa: F811
    admin = sign_in(client, "admin")
    created = client.post(
        "/users", headers=admin, json={"username": "new_cardholder", "password": "test-password"}
    )
    assert created.status_code == 200
    uid = created.json()["id"]
    owner = sign_in(client, "new_cardholder")
    assert client.get("/me", headers=owner).json()["card_activation_required"]
    assert (
        client.get("/projects", headers=owner).json()["error"]["code"] == "PIN_ACTIVATION_REQUIRED"
    )
    assert client.get("/users", headers=owner).status_code == 403
    assert (
        client.get("/me", headers=sign_in(client, "developer")).json()["card_activation_required"]
        is False
    )
    with Session(database[1]) as db, db.begin():
        assert db.get_one(User, uid).card_activation_required
        for i in range(20):
            notify(db, uid, f"Notice {i}", "Private message", "/my-card")
    first = client.get("/notifications", headers=owner).json()
    assert len(first["items"]) == 10 and first["has_more"]
    assert first["unread_count"] == 21
    second = client.get("/notifications?offset=10", headers=owner).json()
    third = client.get("/notifications?offset=20", headers=owner).json()
    assert len(second["items"]) == 10
    assert len(third["items"]) == 1 and not third["has_more"]
    nid = first["items"][0]["id"]
    assert client.post(f"/notifications/{nid}/read", headers=admin).status_code == 404
    for _ in range(2):
        assert client.post(f"/notifications/{nid}/read", headers=owner).status_code == 204
    assert client.get("/notifications", headers=owner).json()["unread_count"] == 20
    assert any(
        n["title"] == "Tài khoản mới"
        for n in client.get("/notifications", headers=admin).json()["items"]
    )
    with database[1].connect() as conn:
        values = conn.execute(
            text("SELECT title, message FROM notifications WHERE user_id = :uid"), {"uid": uid}
        ).all()
        assert all(a.startswith("rpf1:") and b.startswith("rpf1:") for a, b in values)
    assert client.post("/auth/logout", headers=owner).status_code == 204
