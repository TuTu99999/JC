"""Development runner simulator. Run from backend using uv run python ../tools/runner_sim."""

import argparse
import json
from getpass import getpass
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import httpx

RUNNER_STATE = Path(__file__).resolve().parent / ".runner"


def request_json(client: httpx.Client, method: str, path: str, **kwargs):
    response = client.request(method, path, **kwargs)
    response.raise_for_status()
    return response.json()


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    staged = path.with_suffix(".pending")
    staged.write_text(json.dumps(state), encoding="utf-8")
    staged.replace(path)


def download_bundle(
    client: httpx.Client,
    path: str,
    runner: dict[str, str],
    *,
    tampered: bool,
) -> dict:
    bundle = request_json(client, "GET", f"{path}/bundle", headers=runner)
    digest = sha256()
    with client.stream("GET", f"{path}/artifact", headers=runner) as download:
        download.raise_for_status()
        for chunk in download.iter_bytes():
            if tampered and chunk:
                chunk = bytes([chunk[0] ^ 1]) + chunk[1:]
                tampered = False
            digest.update(chunk)
    if digest.hexdigest() != bundle["artifact_sha256"]:
        raise ValueError("APK SHA-256 mismatch. Installation was not committed.")
    return bundle


def run_job(
    client: httpx.Client,
    deployment_id: str,
    runner_token: str,
    approver_token: str,
    simulate: str = "ok",
) -> dict:
    path = f"/runner/jobs/{deployment_id}"
    state_path = RUNNER_STATE / f"{UUID(deployment_id)}.json"
    runner = {"X-Runner-Token": runner_token}
    approver = {"Authorization": f"Bearer {approver_token}"}
    current = request_json(client, "GET", f"/deployments/{deployment_id}", headers=approver)
    if current["status"] in {"SUCCEEDED", "FAILED"}:
        return current
    if current["status"] == "CANCELLED":
        raise ValueError("Deployment was cancelled.")
    if state_path.exists():
        state = json.loads(state_path.read_text(encoding="utf-8"))
    else:
        if current["status"] != "PREPARED":
            raise ValueError("This deployment requires the original runner state to reconcile.")
        bundle = download_bundle(client, path, runner, tampered=simulate == "tampered")
        state = {
            "artifact_sha256": bundle["artifact_sha256"],
            "version_code": bundle["version_code"],
            "commit_key": str(uuid4()),
            "report_key": str(uuid4()),
            "report": None,
        }
        save_state(state_path, state)
    if simulate == "tampered":
        raise ValueError("Use a new prepared deployment for a tampered download test.")
    job = request_json(
        client,
        "POST",
        f"{path}/commit",
        headers={**runner, **approver, "Idempotency-Key": state["commit_key"]},
    )
    if simulate == "timeout" and state["report"] is None:
        return job
    if state["report"] is None:
        succeeded = simulate == "ok"
        state["report"] = {
            "result": "SUCCEEDED" if succeeded else "FAILED",
            "installed_sha256": state["artifact_sha256"] if succeeded else None,
            "observed_version_code": state["version_code"] if succeeded else None,
            "message": "Simulated installation success" if succeeded else "Simulated install error",
        }
        save_state(state_path, state)
    return request_json(
        client,
        "POST",
        f"{path}/report",
        headers={**runner, "Idempotency-Key": state["report_key"]},
        json=state["report"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run")
    run.add_argument("deployment_id")
    run.add_argument("--runner-token-file", type=Path, required=True)
    identity = run.add_mutually_exclusive_group(required=True)
    identity.add_argument("--approver-user")
    identity.add_argument("--operator-user", dest="approver_user", help=argparse.SUPPRESS)
    run.add_argument("--simulate", choices=("ok", "failed", "timeout", "tampered"), default="ok")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=60) as client:
        try:
            login = request_json(
                client,
                "POST",
                "/auth/login",
                json={
                    "username": args.approver_user,
                    "password": getpass(),
                },
            )
            result = run_job(
                client,
                args.deployment_id,
                args.runner_token_file.read_text().strip(),
                login["token"],
                args.simulate,
            )
        except httpx.HTTPStatusError as exc:
            raise SystemExit(f"{exc.response.status_code} {exc.response.text}") from None
        except ValueError as exc:
            raise SystemExit(str(exc)) from None
    print(f"{result['id']} {result['status']}")


if __name__ == "__main__":
    main()
