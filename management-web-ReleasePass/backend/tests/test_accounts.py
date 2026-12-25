from time import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.main import create_app
from app.models.accounts import LoginSession, Project, User
from app.security.policy import Action, require_capability
from app.services.accounts import passwords


@pytest.fixture
def client(database: tuple[Settings, Engine]):
    settings, engine = database
    with Session(engine) as db, db.begin():
        password_hash = passwords.hash("test-password")
        db.add_all(
            [
                User(username="admin", is_admin=True, password_hash=password_hash),
                User(username="developer", password_hash=password_hash),
            ]
        )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def sign_in(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": "test-password"})
    assert response.status_code == 200, response.text
    assert response.json()["expires_at"] > int(time())
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_login_rate_limit(client: TestClient):
    for _ in range(5):
        response = client.post("/auth/login", json={"username": "developer", "password": "bad"})
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "AUTH_INVALID"
    response = client.post("/auth/login", json={"username": "developer", "password": "bad"})
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 900


def test_browser_cookie_restores_same_session_and_logout_revokes_it(client: TestClient):
    browser = {"Origin": "http://127.0.0.1:5173", "X-ReleasePass-Browser": "1"}
    response = client.post(
        "/auth/login", headers=browser, json={"username": "developer", "password": "test-password"}
    )
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert "Domain=" not in cookie
    assert response.headers["cache-control"] == "no-store"
    original = response.json()
    assert client.get("/me").status_code == 401  # Cookie never authorizes business APIs.
    restored = client.post("/auth/session", headers=browser)
    assert restored.status_code == 200 and restored.json() == original
    auth = {**browser, "Authorization": "Bearer " + original["token"]}
    assert client.post("/auth/logout", headers=auth).status_code == 204
    assert client.post("/auth/session", headers=browser).status_code == 401
    assert client.get("/me", headers=auth).status_code == 401


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": "https://evil.invalid", "X-ReleasePass-Browser": "1"},
        {"Origin": "http://127.0.0.1:5173"},
        {
            "Origin": "http://127.0.0.1:5173",
            "X-ReleasePass-Browser": "1",
            "Sec-Fetch-Site": "cross-site",
        },
    ],
)
def test_browser_recovery_rejects_untrusted_origins(client: TestClient, headers: dict[str, str]):
    assert client.post("/auth/session", headers=headers).status_code == 403


@pytest.mark.parametrize("change", ["expired", "revoked", "disabled"])
def test_cookie_cannot_restore_invalidated_login(client: TestClient, database, change: str):
    browser = {"Origin": "http://localhost:5173", "X-ReleasePass-Browser": "1"}
    response = client.post(
        "/auth/login", headers=browser, json={"username": "developer", "password": "test-password"}
    )
    assert response.status_code == 200
    with database[1].begin() as connection:
        if change == "disabled":
            connection.execute(
                update(User).where(User.username == "developer").values(active=False)
            )
        else:
            values = {"expires_at": 0} if change == "expired" else {"revoked_at": int(time())}
            connection.execute(update(LoginSession).values(**values))
    rejected = client.post("/auth/session", headers=browser)
    assert rejected.status_code == 401
    assert "Max-Age=0" in rejected.headers["set-cookie"]


def test_native_login_does_not_set_browser_cookie(client: TestClient):
    response = client.post(
        "/auth/login", json={"username": "developer", "password": "test-password"}
    )
    assert response.status_code == 200
    assert "set-cookie" not in response.headers


def test_production_browser_cookie_requires_secure_origin(client, database):
    settings = database[0].model_copy(
        update={
            "app_env": "prod",
            "browser_session_origins": ["https://releasepass.example.com"],
        }
    )
    headers = {"Origin": "https://releasepass.example.com", "X-ReleasePass-Browser": "1"}
    with TestClient(create_app(settings), base_url="https://releasepass.example.com") as secure:
        response = secure.post(
            "/auth/login",
            headers=headers,
            json={"username": "developer", "password": "test-password"},
        )
        assert response.status_code == 200
        assert "; Secure" in response.headers["set-cookie"]
        assert secure.post("/auth/session", headers=headers).json() == response.json()
        assert (
            secure.post(
                "/auth/session", headers={**headers, "Origin": "http://localhost:5173"}
            ).status_code
            == 403
        )


def test_expired_session_and_logout(client: TestClient, database: tuple[Settings, Engine]):
    headers = sign_in(client, "developer")
    assert client.get("/me", headers=headers).status_code == 200
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert client.get("/me", headers=headers).status_code == 401
    headers = sign_in(client, "developer")
    with database[1].begin() as connection:
        connection.execute(update(LoginSession).values(expires_at=0))
    assert client.get("/me", headers=headers).status_code == 401


def test_admin_user_state_and_session_revocation(client: TestClient):
    admin = sign_in(client, "admin")
    developer = sign_in(client, "developer")
    second_session = sign_in(client, "developer")
    assert client.get("/users", headers=developer).status_code == 403
    admin_id = client.get("/me", headers=admin).json()["id"]
    developer_id = client.get("/me", headers=developer).json()["id"]
    assert (
        client.post(f"/users/{admin_id}/state", headers=admin, json={"active": False}).status_code
        == 409
    )
    for active in (False, True):
        response = client.post(
            f"/users/{developer_id}/state", headers=admin, json={"active": active}
        )
        assert response.status_code == 200
        assert response.json()["active"] is active
        for headers in (developer, second_session):
            assert client.get("/me", headers=headers).status_code == 401


def test_project_permissions(client: TestClient, database: tuple[Settings, Engine]):
    admin = sign_in(client, "admin")
    developer = sign_in(client, "developer")
    response = client.post("/projects", headers=admin, json={"name": "Private Project"})
    assert response.status_code == 200
    project_id = response.json()["id"]
    path = f"/projects/{project_id}/members"
    assert client.get(path, headers=developer).status_code == 403
    assert client.get(path, headers=admin).json() == []
    assert client.get("/me", headers=admin).json()["memberships"] == []
    with Session(database[1]) as db:
        user = db.scalar(select(User).where(User.username == "admin"))
        assert user is not None
        assert db.get(Project, project_id) is not None
        with pytest.raises(ApiError) as error:
            require_capability(db, user, project_id, Action.ARTIFACT_UPLOAD)
        assert error.value.body.code.value == "FORBIDDEN"
    developer_id = client.get("/me", headers=developer).json()["id"]
    for role in ("OPERATOR", "AUDITOR", "ADMIN"):
        response = client.post(path, headers=admin, json={"user_id": developer_id, "role": role})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert client.get(path, headers=admin).json() == []
    for role in ("DEVELOPER", "APPROVER"):
        response = client.post(path, headers=admin, json={"user_id": developer_id, "role": role})
        assert response.status_code == 200
    assert client.get(path, headers=developer).json()[0]["roles"] == ["DEVELOPER", "APPROVER"]
    assert client.delete(f"{path}/{developer_id}/DEVELOPER", headers=admin).status_code == 204
    assert client.get(path, headers=developer).json()[0]["roles"] == ["APPROVER"]
