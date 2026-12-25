import json
import sys
from hashlib import sha256
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import oracle_runner  # noqa: E402


class Backend:
    def __init__(self):
        self.reports = []

    def request(self, method, path, **kwargs):
        if path.endswith("/report"):
            self.reports.append(kwargs["json"])
        return httpx.Response(200, json={"status": "OK"}, request=httpx.Request(method, path))


def install(tmp_path, monkeypatch, android):
    monkeypatch.setattr(oracle_runner, "verify_bundle", lambda bundle, artifact: None)
    artifact = tmp_path / "artifact.apk"
    artifact.write_bytes(b"old apk")
    bundle = {
        "package_name": "com.example.app",
        "artifact_sha256": sha256(b"old apk").hexdigest(),
        "version_code": "102",
        "native_target": {
            "serial": "emulator-5554",
            "action": "ROLLBACK",
            "expected_current_sha256": "a" * 64,
            "expected_current_version": "103",
        },
    }
    backend = Backend()
    journal = tmp_path / "state.json"
    oracle_runner.install_locked(
        backend, "/runner/jobs/job", bundle, {}, "operator", tmp_path, journal, artifact, android
    )
    return backend.reports, json.loads(journal.read_text())["state"]


def test_refused_install_is_reported_failed_with_the_adb_reason(tmp_path, monkeypatch):
    current = {"sha256": "a" * 64, "version_code": "103"}

    class RefusingAndroid:
        def __init__(self, serial, work):
            pass

        def observe(self, package):
            return current

        def install(self, path, rollback):
            assert rollback
            raise RuntimeError("ADB_COMMAND_FAILED_INSTALL:INSTALL_FAILED_VERSION_DOWNGRADE")

    reports, state = install(tmp_path, monkeypatch, RefusingAndroid)
    assert state == "FAILED"
    assert reports == [{
        "result": "FAILED",
        "installed_sha256": "a" * 64,
        "observed_version_code": "103",
        "message": "Install failed: ADB_COMMAND_FAILED_INSTALL:INSTALL_FAILED_VERSION_DOWNGRADE",
    }]
