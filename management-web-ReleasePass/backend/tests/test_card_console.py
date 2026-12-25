import json
import sys
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.oracle_bridge.console import install_console  # noqa: E402
from tools.oracle_bridge.monitor import (  # noqa: E402
    TraceBuffer,
    TracedTransport,
    operation_trace,
)


def test_console_uses_shared_six_digit_pin_controls_without_changing_password_inputs():
    with console() as (client, _, _, _):
        response = client.get("/card-console")
        assert response.status_code == 200
        assert '/card-console/pin-input.js' in response.text
        assert '/card-console/pin-input.css' in response.text
        assert 'maxlength="12"' not in response.text
        assert '[0-9]{6,12}' not in response.text
        assert 'id="password" type="password" autocomplete="current-password"' in response.text
        for asset in ("pin-input.js", "pin-input.css"):
            rendered = client.get("/card-console/" + asset)
            assert rendered.status_code == 200
            assert rendered.headers["cache-control"] == "no-store"


@contextmanager
def console(runner=None, inventory=None, bridge_responses=None):
    sessions = set()
    calls = []
    roles = {
        "approver": ["APPROVER"],
        "admin": [],
        "developer": ["DEVELOPER"],
        "operator": ["APPROVER"],
        "auditor": ["AUDITOR"],
    }
    job = {
        "id": "00000000-0000-4000-8000-000000000001",
        "status": "PREPARED",
        "prepared_by": "operator",
        "request_id": "release",
        "runner_id": "runner",
    }

    def remote(request):
        calls.append(request)
        if request.url.path == "/auth/login":
            username = json.loads(request.content)["username"]
            sessions.add(username)
            return httpx.Response(200, json={"token": username, "expires_at": 9999999999})
        username = request.headers.get("authorization", "").removeprefix("Bearer ")
        if username not in sessions:
            return httpx.Response(401, json={"error": {"code": "AUTH_INVALID"}})
        if request.url.path == "/auth/logout":
            sessions.remove(username)
            return httpx.Response(204)
        if request.url.path == "/oracle/me":
            return httpx.Response(
                200,
                json={
                    "id": username,
                    "username": username,
                    "active": True,
                    "is_admin": username == "admin",
                    "memberships": [{"role": r, "project_id": "project"} for r in roles[username]],
                },
            )
        if inventory and request.url.path in inventory:
            return httpx.Response(200, json=inventory[request.url.path])
        if request.url.path in ("/users", "/projects", "/cards"):
            return httpx.Response(200, json=[])
        if request.url.path == "/deployments/" + job["id"]:
            return httpx.Response(200, json=job)
        if request.url.path == "/release-requests/release":
            return httpx.Response(200, json={"project_id": "project"})
        return httpx.Response(404, json={})

    app = FastAPI()
    trace = TraceBuffer()

    class Transport:
        def transmit(self, command):
            return b"\x90\x00"

    transport = TracedTransport(Transport(), trace, "test-only")

    @app.api_route("/{action:path}", methods=["GET", "POST"])
    def fake_bridge(action: str, request: Request):
        # Register after console below; checks the pairing is server-side only.
        if request.headers.get("x-bridge-token") != "pairing-secret":
            raise HTTPException(401)
        transport.transmit(bytes.fromhex("8020000006313233343536"))
        if bridge_responses and action in bridge_responses:
            return bridge_responses[action]
        return {"ok": True, "action": action}

    # A catch-all must stay behind the console routes.
    fallback = app.router.routes.pop()
    with httpx.Client(transport=httpx.MockTransport(remote), base_url="http://backend") as backend:
        install_console(app, backend, "pairing-secret", {"provider": "test"}, runner=runner)
        app.router.routes.append(fallback)
        with TestClient(app) as client:
            yield client, calls, roles, trace


def test_enrollment_lists_active_cardholders_without_an_active_card():
    data = {
        "/users": [
            {"id": "existing", "active": True},
            {"id": "new", "active": True},
            {"id": "developer", "active": True},
        ],
        "/cards": [
            {"owner_id": "existing", "status": "ACTIVE"},
            {"owner_id": "new", "status": "REVOKED"},
        ],
        "/projects": [{"id": "project"}],
        "/projects/project/members": [
            {"id": "existing", "roles": ["APPROVER"]},
            {"id": "new", "roles": ["APPROVER"]},
            {"id": "developer", "roles": ["DEVELOPER"]},
        ],
    }
    with console(inventory=data) as (client, _, _, _):
        client.post("/card-console/login", json={"username": "admin", "password": "test"})
        result = client.get("/card-console/users/list", headers={"Authorization": "Bearer admin"})
        assert result.status_code == 200
        assert [u["id"] for u in result.json()] == ["new", "developer"]


def test_personalization_indexes_fresh_apdu_identity_instead_of_cached_blank():
    from types import SimpleNamespace

    observed = []
    fresh = {"personalized": True, "card_id": "new-card", "user_id": "new-owner"}
    with console(
        bridge_responses={
            "enrollments/personalize": {"id": "new-card", "owner_id": "new-owner"},
            "session": fresh,
        }
    ) as (client, _, _, _):
        client.app.state.bridge = {"info": {"personalized": False}}
        client.app.state.card_slots = SimpleNamespace(observe=observed.append)
        client.post("/card-console/login", json={"username": "admin", "password": "test"})
        response = client.post(
            "/card-console/bridge/enrollments/personalize",
            json={},
            headers={"Authorization": "Bearer admin"},
        )
        assert response.status_code == 200
        assert observed == [fresh]


def test_only_admin_can_resolve_issued_and_inactive_card_owners():
    data = {
        "/users": [
            {"id": "existing", "username": "owner", "active": True, "password_hash": "private"},
            {"id": "old", "username": "old-owner", "active": False},
        ]
    }
    with console(inventory=data) as (client, _, _, _):
        for username in ("admin", "approver", "operator"):
            client.post("/card-console/login", json={"username": username, "password": "test"})
            response = client.get(
                "/card-console/users/list?all_accounts=true",
                headers={"Authorization": "Bearer " + username},
            )
            if username == "admin":
                assert response.status_code == 200
                assert response.json() == [
                    {"id": "existing", "username": "owner", "active": True},
                    {"id": "old", "username": "old-owner", "active": False},
                ]
            else:
                assert response.status_code == 403


@pytest.mark.parametrize("username", ["auditor"])
def test_console_rejects_roles_without_card_responsibility_and_revokes_login(username):
    with console() as (client, calls, _, _):
        response = client.post(
            "/card-console/login", json={"username": username, "password": "test"}
        )
        assert response.status_code == 403
        assert calls[-1].url.path == "/auth/logout"


def test_console_localhost_iframe_navigation_does_not_relax_api_origin_checks():
    navigation = {
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Dest": "iframe",
        "Sec-Fetch-Mode": "navigate",
    }
    with console() as (client, calls, _, _):
        for origin in (None, "http://localhost:5173", "http://127.0.0.1:5173"):
            headers = navigation | ({"Origin": origin} if origin else {})
            page = client.get("/card-console", headers=headers)
            assert page.status_code == 200
            assert (
                "frame-ancestors http://127.0.0.1:5173 http://localhost:5173;"
                in (page.headers["content-security-policy"])
            )
            assert client.get("/card-console/auth/context", headers=headers).status_code == 403
            assert client.get("/card-console/bridge/readers", headers=headers).status_code == 403
            assert (
                client.post(
                    "/card-console/login",
                    headers=headers,
                    json={"username": "approver", "password": "test"},
                ).status_code
                == 403
            )
        assert (
            client.get(
                "/card-console", headers=navigation | {"Origin": "https://evil.test"}
            ).status_code
            == 403
        )
        assert (
            client.get("/card-console", headers=navigation | {"Host": "evil.test"}).status_code
            == 403
        )
        assert not calls  # Rejected requests never reach the backend or the card.


def test_console_auth_origin_scope_and_pairing_stays_on_server():
    with console() as (client, _, roles, trace):
        page = client.get("/card-console")
        assert page.status_code == 200 and "Lưu email lên thẻ" in page.text
        assert page.headers["cache-control"] == "no-store"
        assert "frame-ancestors http://127.0.0.1:5173" in page.headers["content-security-policy"]
        for asset in ("console.js", "console.css"):
            assert client.get("/card-console/" + asset).status_code == 200
        assert client.get("/card-console/bridge/readers").status_code == 401
        assert client.get("/card-console", headers={"Host": "evil.test"}).status_code == 403
        assert (
            client.post(
                "/card-console/login",
                json={"username": "approver", "password": "test"},
                headers={"Origin": "https://evil.test"},
            ).status_code
            == 403
        )
        login = client.post(
            "/card-console/login", json={"username": "approver", "password": "test"}
        )
        assert login.status_code == 200 and "pairing-secret" not in login.text
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        trace.append({"tx": "other user's event"})
        response = client.post(
            "/card-console/bridge/verify-pin", headers=headers, json={"pin": "123456"}
        )
        assert response.status_code == 200 and response.json()["result"]["ok"]
        assert len(response.json()["events"]) == 1
        assert "123456" not in response.text and "31 32 33 34 35 36" not in response.text
        assert "other user's event" not in response.text
        assert response.json()["events"][0]["sw"] == "9000"
        assert (
            client.post("/card-console/bridge/transmit", headers=headers, json={}).status_code
            == 404
        )
        assert (
            client.post(
                "/card-console/bridge/enrollments/prepare", headers=headers, json={}
            ).status_code
            == 403
        )
        assert client.get("/card-console/users/list", headers=headers).status_code == 403
        assert (
            client.post("/card-console/bridge/profile", headers=headers, content="[]").status_code
            == 422
        )
        assert (
            client.post(
                "/card-console/bridge/profile", headers=headers, content="x" * 65537
            ).status_code
            == 413
        )
        roles["approver"] = []
        assert client.get("/card-console/bridge/readers", headers=headers).status_code == 403


def test_admin_cannot_verify_pin_or_sign_without_explicit_approver_role():
    with console() as (client, _, roles, _):
        login = client.post("/card-console/login", json={"username": "admin", "password": "test"})
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        assert client.get("/card-console/bridge/readers", headers=headers).status_code == 200
        assert client.get("/card-console/users/list", headers=headers).status_code == 200
        for operation in ("verify-pin", "change-pin", "profile", "decisions/sign"):
            assert (
                client.post(
                    "/card-console/bridge/" + operation, headers=headers, json={}
                ).status_code
                == 403
            )
        roles["admin"] = ["APPROVER"]
        assert (
            client.post(
                "/card-console/bridge/verify-pin", headers=headers, json={"pin": "123456"}
            ).status_code
            == 200
        )
        assert client.post("/card-console/logout", headers=headers).status_code == 200
        assert client.get("/card-console/bridge/readers", headers=headers).status_code == 401


def test_trace_capture_is_isolated_from_global_events_and_resets():
    trace = TraceBuffer()
    trace.append({"tx": "outside"})
    captured = []
    context = operation_trace.set(captured)
    try:
        trace.append({"tx": "inside"})
    finally:
        operation_trace.reset(context)
    trace.append({"tx": "outside again"})
    assert [event["tx"] for event in captured] == ["inside"]
    assert len(trace.read(0, 100)["events"]) == 3


def test_deploying_approver_is_project_and_preparer_bound():
    executed = []

    def run(job, token):
        executed.append((job["id"], token))
        return {"status": "SUCCEEDED"}

    with console(runner=run) as (client, _, roles, _):
        login = client.post(
            "/card-console/login", json={"username": "operator", "password": "test"}
        )
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        assert (
            client.get("/card-console/auth/context", headers=headers).json()["user"]["username"]
            == "operator"
        )
        assert client.get("/card-console/bridge/readers", headers=headers).status_code == 200
        assert (
            client.post(
                "/card-console/bridge/verify-pin", headers=headers, json={"pin": "123456"}
            ).status_code
            == 200
        )
        path = "/card-console/runner/00000000-0000-4000-8000-000000000001"
        assert client.get(path, headers=headers).status_code == 200
        assert client.post(path + "/run", headers=headers).json()["status"] == "SUCCEEDED"
        assert executed == [("00000000-0000-4000-8000-000000000001", "operator")]
        admin = client.post(
            "/card-console/login", json={"username": "admin", "password": "test"}
        ).json()
        assert (
            client.post(
                path + "/run", headers={"Authorization": "Bearer " + admin["token"]}
            ).status_code
            == 403
        )
        roles["admin"] = ["APPROVER"]
        assert (
            client.post(
                path + "/run", headers={"Authorization": "Bearer " + admin["token"]}
            ).status_code
            == 403
        )
        roles["operator"] = []
        assert client.post(path + "/run", headers=headers).status_code == 403
