"""Invoke the existing verified native runner; no token is sent to the browser."""

import json
import re
import threading
from importlib import import_module
from pathlib import Path
from typing import Any

import httpx
from fastapi import HTTPException


def create_runner(card_root: Path, repo: Path, backend: Any) -> Any:
    lock = threading.Lock()

    def execute(job: dict[str, Any], operator_token: str) -> Any:
        # The card workspace is selected at startup, not installed into this repo.
        android = import_module("releasepass.runner")
        native = import_module("tools.oracle_runner")

        path = card_root / "data/runner-config.json"
        if not path.exists():
            raise HTTPException(503, detail={"code": "LOCAL_RUNNER_NOT_CONFIGURED"})
        config = json.loads(path.read_text(encoding="utf-8"))
        if config.get("id") != job["runner_id"]:
            raise HTTPException(409, detail={"code": "RUNNER_TARGET_MISMATCH"})
        if not lock.acquire(blocking=False):
            raise HTTPException(409, detail={"code": "RUNNER_BUSY"})
        try:
            bundle = backend.get(
                f"/runner/jobs/{job['id']}/bundle", headers={"X-Runner-Token": config["token"]}
            )
            bundle.raise_for_status()
            target = bundle.json().get("native_target")
            if not target or target.get("deployment_id") != job["id"]:
                raise ValueError("DEPLOYMENT_TARGET_MISMATCH")
            # Check boot readiness before creating an immutable attempt/artifact.
            # A powered-off emulator should be retryable after it is switched on.
            probe = android.Android(target["serial"], repo / ".runtime")
            try:
                ready = probe.command("get-state").strip() == "device"
                booted = probe.command("shell", "getprop", "sys.boot_completed").strip() == "1"
            except (RuntimeError, OSError):
                ready = booted = False
            if not ready or not booted:
                raise HTTPException(409, detail={"code": "EMULATOR_UNAVAILABLE"})
            return native.run(
                backend,
                job["id"],
                config["token"],
                operator_token,
                repo / ".runtime/oracle-runner" / job["id"],
                android.Android,
                android.read_locked,
            )
        except (ValueError, RuntimeError, OSError, httpx.HTTPError) as error:
            code = str(error).split(";", 1)[0]
            if not re.fullmatch(r"[A-Z_]{3,80}", code):
                code = "RUNNER_FAILED_CHECK_STATUS"
            raise HTTPException(409, detail={"code": code}) from None
        finally:
            lock.release()

    return execute
