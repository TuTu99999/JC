from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.models.cards import Enrollment
from app.services.accounts import passwords


def test_only_a_new_cardholder_opens_their_own_enrollment(
    database: tuple[Settings, Engine],
) -> None:
    settings, engine = database
    with Session(engine, expire_on_commit=False) as db, db.begin():
        project = Project(name="Self")
        users = {
            "fresh": User(
                username="fresh", password_hash=passwords.hash("t"), card_activation_required=True
            ),
            "settled": User(username="settled", password_hash=passwords.hash("t")),
        }
        db.add_all([project, *users.values()])
        db.flush()
        db.add_all(
            Membership(project_id=project.id, user_id=user.id, role=Role.APPROVER)
            for user in users.values()
        )
    with TestClient(create_app(settings)) as client:
        auth = {
            name: {
                "Authorization": "Bearer "
                + client.post("/auth/login", json={"username": name, "password": "t"}).json()[
                    "token"
                ]
            }
            for name in users
        }

        def enroll(caller: str, owner: str):
            return client.post(
                "/cards/enrollments",
                headers=auth[caller],
                json={"user_id": users[owner].id, "pin_validity_days": 365, "key_validity_days": 7},
            )

        assert enroll("fresh", "settled").status_code == 403
        assert enroll("settled", "settled").status_code == 403
        own = enroll("fresh", "fresh")
        assert own.status_code == 200, own.text
        with Session(engine) as db:
            row = db.get_one(Enrollment, own.json()["id"])
            # The owner cannot choose a longer PIN lifetime than the Admin default.
            assert (row.admin_id, row.pin_validity_days, row.key_validity_days) == (
                users["fresh"].id,
                90,
                365,
            )
        # Other card APIs stay closed until the owner finishes activation.
        assert client.get("/cards", headers=auth["fresh"]).status_code == 403
