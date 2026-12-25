import json
from collections.abc import Iterator
from importlib import import_module
from pathlib import Path
from re import sub
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from test_permission_matrix import (
    APK_V2,
    PASSWORD,
    REASON,
    RUNNER_TOKEN,
    Seeded,
    assert_status,
    exercise_endpoint,
    seeded,
)

from app.config import Settings
from app.main import create_app

__all__ = ["seeded"]


@pytest.fixture
def simulators(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    card = import_module("tools.card_sim.__main__")
    runner = import_module("tools.runner_sim.__main__")
    monkeypatch.setattr(card, "CARDS", tmp_path / "cards")
    monkeypatch.setattr(runner, "RUNNER_STATE", tmp_path / "runner")
    return card, runner


def test_01_project_capabilities(seeded: Seeded) -> None:
    expected = {}
    for name, user, role, actions in (
        ("Acceptance A", "accept_dev", "DEVELOPER", {"artifact.upload", "request.manage_own"}),
        ("Acceptance B", "accept_appr", "APPROVER", {"request.review", "deployment.run_own"}),
    ):
        account = assert_status(
            seeded.send("admin", "POST", "/users", {"username": user, "password": PASSWORD}),
            200,
        )
        project = assert_status(seeded.send("admin", "POST", "/projects", {"name": name}), 200)
        for user_id in (seeded.users["multi1"], account["id"]):
            assert_status(
                seeded.send(
                    "admin",
                    "POST",
                    f"/projects/{project['id']}/members",
                    {"user_id": user_id, "role": role},
                ),
                200,
            )
        expected[project["id"]] = role, actions
    me = assert_status(seeded.send("multi1", "GET", "/me"), 200)
    assert me["system_capabilities"] == []
    visible = {row["project_id"]: row for row in me["projects"]}
    for project_id, (role, actions) in expected.items():
        assert visible[project_id]["roles"] == [role]
        assert (
            set(visible[project_id]["capabilities"])
            & {
                "artifact.upload",
                "request.manage_own",
                "request.review",
                "deployment.run_own",
            }
            == actions
        )


def test_02_developer_upload_and_direct_denials(seeded: Seeded) -> None:
    assert (
        assert_status(exercise_endpoint(seeded, "dev1", "upload"), 200)["sha256"]
        == APK_V2["sha256"]
    )
    for endpoint in ("signing-challenges", "audit-events"):
        assert_status(exercise_endpoint(seeded, "dev1", endpoint), 403)
    approval = seeded.approval(seeded.release(submit=True))
    assert_status(seeded.prepare("dev1", approval), 403)
    job = assert_status(seeded.prepare("appr1", approval), 200)
    assert_status(seeded.commit("dev1", job["id"]), 403)


def use_session(seeded: Seeded, user: str) -> str:
    assert_status(seeded.send(user, "GET", "/me"), 200)
    token = seeded.tokens[user]
    seeded.client.headers["Authorization"] = f"Bearer {token}"
    return token


def test_03_approver_sign_prepare_and_run(seeded: Seeded, simulators) -> None:
    card, runner = simulators
    for endpoint in ("upload", "release-create", "audit-events"):
        assert_status(exercise_endpoint(seeded, "appr1", endpoint), 403)
    release = f"/release-requests/{seeded.release(submit=True)}"
    comparison = assert_status(seeded.send("appr1", "GET", f"{release}/comparison"), 200)
    card.save_card(
        card.card_file(seeded.card),
        {
            "private_scalar": hex(seeded.signing_key.private_numbers().private_value),
            "sign_counter": "0",
            "balance": "1",
            "receipts": [],
        },
    )
    challenge = assert_status(
        seeded.send(
            "appr1",
            "POST",
            f"{release}/signing-challenges",
            seeded.challenge_body(comparison["comparison_version"]),
        ),
        200,
    )
    token = use_session(seeded, "appr1")
    approval = card.sign_challenge(seeded.client, challenge, confirm=False)
    job = assert_status(seeded.prepare("appr1", approval), 200)
    assert job["prepared_by"] == seeded.users["appr1"]
    with pytest.raises(ValueError, match="APK SHA-256 mismatch"):
        runner.run_job(seeded.client, job["id"], RUNNER_TOKEN, token, simulate="tampered")
    path = f"/deployments/{job['id']}"
    assert assert_status(seeded.send("appr1", "GET", path), 200)["status"] == "PREPARED"
    result = runner.run_job(seeded.client, job["id"], RUNNER_TOKEN, token)
    assert result["status"] == "SUCCEEDED"
    assert result["installed_sha256"] == challenge["descriptor"]["artifact_sha256"]


def test_04_requester_and_pure_admin_cannot_sign_or_deploy(seeded: Seeded) -> None:
    release = seeded.release("dev_appr", submit=True)
    path = f"/release-requests/{release}"
    comparison = assert_status(seeded.send("appr1", "GET", f"{path}/comparison"), 200)
    body = seeded.challenge_body(comparison["comparison_version"])
    denied = seeded.send("dev_appr", "POST", f"{path}/signing-challenges", body)
    assert assert_status(denied, 403)["error"]["code"] == "SELF_APPROVAL_FORBIDDEN"
    assert_status(seeded.send("admin", "POST", f"{path}/signing-challenges", body), 403)
    assert_status(exercise_endpoint(seeded, "admin", "upload"), 403)
    approval = seeded.approval(release)
    denied = seeded.prepare("dev_appr", approval)
    assert assert_status(denied, 403)["error"]["code"] == "SELF_DEPLOY_FORBIDDEN"
    assert_status(seeded.prepare("admin", approval), 403)
    job = assert_status(seeded.prepare("appr1", approval), 200)
    for user in ("admin", "appr2"):
        assert assert_status(seeded.commit(user, job["id"]), 403)["error"]["code"] == (
            "PREPARER_MISMATCH"
        )
    member = f"/projects/{seeded.project}/members/{seeded.users['appr1']}/APPROVER"
    assert_status(seeded.send("admin", "DELETE", member), 204)
    assert_status(seeded.commit("appr1", job["id"]), 403)


def test_05_pin_preserves_card_data_without_quota(seeded: Seeded, simulators) -> None:
    card, _ = simulators
    use_session(seeded, "admin")
    enrolled = card.enroll(seeded.client, SimpleNamespace(owner_id=seeded.users["appr2"]))
    card_id = enrolled["id"]
    local_file = card.card_file(card_id)
    local = json.loads(local_file.read_text(encoding="utf-8"))
    change = SimpleNamespace(card_id=card_id, command="change-pin")
    before = local_file.read_bytes()
    use_session(seeded, "appr1")
    with pytest.raises(SystemExit, match="403"):
        card.owner_command(seeded.client, change)
    assert local_file.read_bytes() == before
    use_session(seeded, "appr2")
    updated = card.owner_command(seeded.client, change)
    assert updated["id"] == card_id and updated["last_sign_counter"] == "1"
    assert json.loads(local_file.read_bytes()) == {**local, "sign_counter": "1"}
    reconnected = card.owner_command(
        seeded.client, SimpleNamespace(card_id=card_id, command="show")
    )
    assert reconnected == updated
    assert_status(seeded.send("appr2", "GET", "/me/quota"), 404)


def test_06_revision_and_revoked_approval_block_deployment(seeded: Seeded) -> None:
    release = seeded.release()
    path = f"/release-requests/{release}"
    proof = seeded.submission(release)
    assert_status(seeded.send("dev1", "POST", f"{path}/submit", {**proof, "revision": 2}), 409)
    assert_status(seeded.send("dev1", "POST", f"{path}/submit", proof), 200)
    approval = seeded.approval(release)
    revoked = seeded.send("admin", "POST", f"/approvals/{approval['id']}/emergency-revoke", REASON)
    assert assert_status(revoked, 200)["status"] == "REVOKED"
    assert_status(seeded.prepare("appr1", approval), 409)


def api_routes(routes: list) -> Iterator[APIRoute]:
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from api_routes(route.original_router.routes)


def test_all_backend_routes_require_authentication(database: tuple[Settings, Engine]) -> None:
    app = create_app(database[0])
    public = {("GET", "/health"), ("POST", "/auth/login")}
    registered = set()
    with TestClient(app) as client:
        for route in api_routes(app.routes):
            for method in route.methods:
                name = (method, route.path)
                assert name not in registered, name
                registered.add(name)
                if name in public:
                    continue
                url = sub(r"\{[^}]+\}", "11111111-1111-4111-8111-111111111111", route.path)
                # Recovery is cookie-authenticated and additionally requires
                # a trusted browser Origin. Without a cookie it still must
                # reject the request, even from an allowed browser.
                headers = (
                    {"Origin": "http://127.0.0.1:5173", "X-ReleasePass-Browser": "1"}
                    if name == ("POST", "/auth/session")
                    else {}
                )
                response = client.request(method, url, headers=headers)
                assert response.status_code == 401, (method, url, response.text)
                assert response.json()["error"]["code"] == "AUTH_INVALID"
    assert public <= registered and len(registered) >= 80


def test_required_mutations_publish_idempotency_header() -> None:
    paths = create_app().openapi()["paths"]
    assert paths["/runner/jobs/{deployment_id}/commit"]["post"]["security"] == [
        {"HTTPBearer": [], "APIKeyHeader": []}
    ]
    locations = [
        ("post", "/projects/{project_id}/environments"),
        ("post", "/environments/{environment_id}/devices"),
        ("post", "/runners"),
        ("post", "/runners/{runner_id}/disable"),
        ("post", "/runners/{runner_id}/rotate-token"),
        ("post", "/artifacts"),
        ("post", "/release-requests"),
        ("put", "/release-requests/{request_id}"),
        ("post", "/rollback-requests"),
        ("post", "/v2/release-requests"),
        ("put", "/v2/release-requests/{request_id}"),
        ("post", "/v2/rollback-requests"),
        ("post", "/approvals/{approval_id}/revocation-challenges"),
        ("post", "/signing-challenges/{challenge_id}/complete"),
        ("post", "/deployments/prepare"),
        ("post", "/v2/deployments/prepare"),
        ("post", "/runner/jobs/{deployment_id}/commit"),
        ("post", "/runner/jobs/{deployment_id}/report"),
        ("put", "/projects/{project_id}/approval-policy"),
        ("put", "/me/profile"),
        ("put", "/me/profile/photo"),
    ]
    locations += [
        ("post", "/release-requests/{request_id}/" + suffix)
        for suffix in (
            "submit",
            "withdraw",
            "reject",
            "resubmit",
            "signing-challenges",
            "verification-tests",
        )
    ]
    locations += [
        ("post", "/cards/{card_id}/" + suffix)
        for suffix in ("receipt-archives", "revocation-sync", "pin-events")
    ]
    locations += [("post", "/projects/{project_id}/" + suffix) for suffix in ("freeze", "unfreeze")]
    locations.append(("post", "/v2/release-requests/{request_id}/signing-challenges"))
    for method, route in locations:
        assert any(
            param["in"] == "header" and param["name"] == "Idempotency-Key"
            for param in paths[route][method]["parameters"]
        ), (method, route)
