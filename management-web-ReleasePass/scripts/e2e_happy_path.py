"""Exercise the release flow against a running development API."""

import argparse
import json
from pathlib import Path
from subprocess import run
from sys import executable, path
from time import time
from types import SimpleNamespace
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
path.insert(0, str(ROOT))
path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402

from tools.card_sim.__main__ import card_file, claim_grant, enroll, sign_challenge  # noqa: E402
from tools.runner_sim.__main__ import run_job  # noqa: E402


def call(client: httpx.Client, method: str, route: str, **kwargs):
    headers = {"Idempotency-Key": str(uuid4()), **kwargs.pop("headers", {})}
    response = client.request(method, route, headers=headers, **kwargs)
    if response.is_error:
        raise RuntimeError(f"{method} {route}: HTTP {response.status_code} {response.text}")
    return response.json()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    settings = Settings()
    if settings.app_env != "dev" or settings.dev_seed_password is None:
        raise SystemExit("Requires APP_ENV=dev and DEV_SEED_PASSWORD.")
    run([executable, "-m", "app.cli", "seed-dev"], cwd=BACKEND, check=True)
    password = settings.dev_seed_password.get_secret_value()
    fixture_path = BACKEND / "tests" / "fixtures" / "apk"
    fixture = json.loads((fixture_path / "fixtures.json").read_text(encoding="utf-8"))[0]
    with httpx.Client(base_url=args.url, timeout=60) as client:

        def login(user: str) -> str:
            login_data = call(
                client,
                "POST",
                "/auth/login",
                json={
                    "username": user,
                    "password": password,
                },
            )
            token = login_data["token"]
            client.headers["Authorization"] = f"Bearer {token}"
            return token

        login("admin")
        projects = call(client, "GET", "/projects")
        project = next(row for row in projects if row["name"] == "P1-Demo")
        project_path = f"/projects/{project['id']}"
        policy_path = f"{project_path}/apk-policy"
        found = client.get(policy_path)
        policy = {field: fixture[field] for field in ("package_name", "certificate_sha256")}
        if found.status_code == 404:
            call(client, "PUT", policy_path, json=policy)
        else:
            found.raise_for_status()
            if any(found.json()[field] != value for field, value in policy.items()):
                raise RuntimeError("P1-Demo uses a policy different from the E2E fixtures.")
        environment = next(
            row
            for row in call(client, "GET", f"{project_path}/environments")
            if row["name"] == "staging"
        )
        device = next(
            row
            for row in call(client, "GET", f"/environments/{environment['id']}/devices")
            if row["serial"] == "emulator-5554"
        )
        runner = next(
            row for row in call(client, "GET", "/runners") if row["id"] == device["runner_id"]
        )
        runner_token = call(
            client,
            "POST",
            f"/runners/{runner['id']}/rotate-token",
            json={
                "expected_version": runner["version"],
            },
        )["token"]
        approver = next(row for row in call(client, "GET", "/users") if row["username"] == "appr1")
        card = next(
            (
                row
                for row in call(client, "GET", "/cards")
                if row["owner_id"] == approver["id"] and row["status"] == "ACTIVE"
            ),
            None,
        )
        if card is None:
            card = enroll(client, SimpleNamespace(owner_id=approver["id"]))
        if not card_file(card["id"]).exists():
            raise RuntimeError("appr1 already has an active card without a local simulator key.")
        grant = call(
            client,
            "POST",
            f"/cards/{card['id']}/quota-grants",
            json={
                "amount": "1",
                "reason": "End-to-end signing quota",
                "claim_expires_at": int(time()) + 600,
            },
        )
        login("appr1")
        claim_grant(client, grant["id"], confirm=False)
        login("dev1")
        artifact = call(
            client,
            "POST",
            "/artifacts",
            params={"project_id": project["id"]},
            content=(fixture_path / fixture["file"]).read_bytes(),
            headers={"Content-Type": "application/octet-stream"},
        )
        draft = call(
            client,
            "POST",
            "/release-requests",
            json={
                "project_id": project["id"],
                "artifact_id": artifact["id"],
                "environment_id": environment["id"],
                "device_id": device["id"],
                "approver_id": approver["id"],
                "reason": "End-to-end release check",
            },
        )
        release_path = f"/release-requests/{draft['id']}"
        submitted = call(
            client, "POST", f"{release_path}/submit", json={"revision": draft["revision"]}
        )
        login("appr1")
        comparison = call(client, "GET", f"{release_path}/comparison")
        challenge = call(
            client,
            "POST",
            f"{release_path}/signing-challenges",
            json={
                "revision": submitted["revision"],
                "card_id": card["id"],
                "comparison_version": comparison["comparison_version"],
                "comparison_ack": True,
            },
        )
        approval = sign_challenge(client, challenge, confirm=False)
        approver_token = login("appr1")
        job = call(
            client,
            "POST",
            "/deployments/prepare",
            json={
                "approval_id": approval["id"],
                "runner_id": runner["id"],
            },
        )
        result = run_job(client, job["id"], runner_token, approver_token)
        history = call(client, "GET", f"{project_path}/history")
        recorded = next(row for row in history["deployments"] if row["id"] == result["id"])
        assert recorded["status"] == "SUCCEEDED"
        assert recorded["installed_sha256"] == fixture["sha256"]
        print(f"{result['id']} SUCCEEDED sha256={recorded['installed_sha256']}")


if __name__ == "__main__":
    main()
