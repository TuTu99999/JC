import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.oracle_bridge import local_runner  # noqa: E402


def test_offline_emulator_does_not_create_attempt_and_local_runner_binding_is_enforced(
    tmp_path, monkeypatch
):
    root = tmp_path / "card"
    (root / "data").mkdir(parents=True)
    (root / "data/runner-config.json").write_text(
        json.dumps({"id": "runner", "token": "server-secret"})
    )
    ready = False
    executed = []

    class Android:
        def __init__(self, serial, work):
            assert serial == "emulator-5554"

        def command(self, *args):
            if not ready:
                raise RuntimeError("ADB_COMMAND_FAILED")
            return "device" if args[0] == "get-state" else "1"

    def native_run(*args):
        executed.append(args)
        return {"status": "SUCCEEDED"}

    modules = {
        "releasepass.runner": SimpleNamespace(Android=Android, read_locked=None),
        "tools.oracle_runner": SimpleNamespace(run=native_run),
    }
    monkeypatch.setattr(local_runner, "import_module", modules.__getitem__)

    class Backend:
        def get(self, path, headers):
            assert headers == {"X-Runner-Token": "server-secret"}
            return httpx.Response(
                200,
                json={"native_target": {"deployment_id": "job", "serial": "emulator-5554"}},
                request=httpx.Request("GET", "http://backend" + path),
            )

    run = local_runner.create_runner(root, tmp_path / "repo", Backend())
    job = {"id": "job", "runner_id": "runner"}
    with pytest.raises(HTTPException) as error:
        run(job, "operator-session")
    assert error.value.detail["code"] == "EMULATOR_UNAVAILABLE"
    assert not executed and not (tmp_path / "repo/.runtime/oracle-runner/job").exists()
    ready = True
    assert run(job, "operator-session")["status"] == "SUCCEEDED"
    assert len(executed) == 1 and executed[0][2] == "server-secret"
    with pytest.raises(HTTPException) as error:
        run({"id": "job2", "runner_id": "different"}, "operator-session")
    assert error.value.detail["code"] == "RUNNER_TARGET_MISMATCH"
