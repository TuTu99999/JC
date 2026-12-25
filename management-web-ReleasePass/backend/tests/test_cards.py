from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.security.card_signatures import card_event_hash, signed_counter_message
from app.services.accounts import passwords


def test_card_enrollment_access_archive_and_pin(database: tuple[Settings, Engine]) -> None:
    settings, engine = database
    with Session(engine, expire_on_commit=False) as db, db.begin():
        pass_hash = passwords.hash("card-test")
        project = Project(name="Test")
        users = {
            username: User(username=username, password_hash=pass_hash, is_admin=is_admin)
            for username, is_admin in (
                ("admin", True),
                ("admin2", True),
                ("approver", False),
                ("other_approver", False),
            )
        }
        db.add_all([project, *users.values()])
        db.flush()
        db.add_all(
            [
                Membership(project_id=project.id, user_id=users["approver"].id, role=Role.APPROVER),
                Membership(
                    project_id=project.id, user_id=users["other_approver"].id, role=Role.APPROVER
                ),
            ]
        )
    with TestClient(create_app(settings)) as client:
        auth = {}
        for username in users:
            response = client.post(
                "/auth/login",
                json={"username": username, "password": "card-test"},
            )
            assert response.status_code == 200
            auth[username] = {"Authorization": f"Bearer {response.json()['token']}"}
        create = client.post(
            "/cards/enrollments",
            headers=auth["admin"],
            json={
                "user_id": users["approver"].id,
                "pin_validity_days": 180,
                "key_validity_days": 365,
            },
        )
        assert create.status_code == 200, create.text
        enrollment = create.json()
        path = f"/cards/enrollments/{enrollment['id']}/complete"
        key = ec.generate_private_key(ec.SECP256R1())

        def sign(message: bytes) -> str:
            return key.sign(message, ec.ECDSA(hashes.SHA256())).hex()

        public = (
            key.public_key()
            .public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
            .hex()
        )
        proof = {"public_key_hex": public, "proof_signature_hex": sign(b"wrong nonce")}
        assert client.post(path, headers=auth["admin"], json=proof).status_code == 409
        proof["proof_signature_hex"] = sign(bytes.fromhex(enrollment["nonce"]))
        assert client.post(path, headers=auth["admin2"], json=proof).status_code == 403
        response = client.post(path, headers=auth["admin"], json=proof)
        assert response.status_code == 200, response.text
        card_id = response.json()["id"]
        card_path = f"/cards/{card_id}"
        assert client.get(card_path, headers=auth["other_approver"]).status_code == 403
        assert client.get("/cards", headers=auth["other_approver"]).status_code == 403
        owner = {**auth["approver"], "Idempotency-Key": "test-card-event"}
        descriptor_hash = bytes.fromhex("10" * 32)
        receipt = {
            "key_version": 1,
            "descriptor_hash": descriptor_hash.hex(),
            "sign_counter": "1",
            "signature_hex": sign(b"wrong receipt"),
        }
        result = client.post(
            f"{card_path}/receipt-archives",
            headers=owner,
            json={"receipts": [receipt]},
        )
        assert result.status_code == 409
        receipt["signature_hex"] = sign(signed_counter_message(descriptor_hash, "1"))
        result = client.post(
            f"{card_path}/receipt-archives",
            headers=owner,
            json={"receipts": [receipt]},
        )
        assert result.status_code == 200
        assert client.get(card_path, headers=owner).json()["last_sign_counter"] == "0"
        digest = card_event_hash("releasepass.card.pin-event.v1", card_id, 1)
        event = {
            "key_version": 1,
            "sign_counter": "2",
            "signature_hex": sign(signed_counter_message(digest, "2")),
        }
        changed = client.post(f"{card_path}/pin-events", headers=owner, json=event)
        assert changed.status_code == 200
        assert changed.json()["last_sign_counter"] == "2"
        assert (
            client.post(f"{card_path}/pin-events", headers=owner, json=event).json()
            == changed.json()
        )
