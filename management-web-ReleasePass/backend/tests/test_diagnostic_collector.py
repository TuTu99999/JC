import json
from pathlib import Path
from time import time

import pytest
from tools.diagnostic_collector.__main__ import ReadOnlyAndroid, safe_text


def task():
    return {
        "serial": "emulator-5554",
        "package_name": "com.demo.app",
        "claim_token": "x" * 40,
        "expected_sha256": "ab" * 32,
        "expected_version_code": "2",
        "runtime_allowed": True,
        "window_start": int(time()) - 100,
        "window_end": int(time()) + 5,
    }


def test_collector_fixed_read_only_commands_and_redaction(monkeypatch):
    calls = []

    def read(self, serial, *args):
        calls.append((serial, args))
        if args == ("get-state",):
            return "device"
        if args[-1] == "sys.boot_completed":
            return "1"
        if args[-1] == "ro.build.version.sdk":
            return "35"
        if args[:3] == ("shell", "dumpsys", "package"):
            return "userId=12345 versionCode=2\nversionName=2.0"
        if args[:3] == ("shell", "pm", "list"):
            return "package:com.demo.app\n"
        if args[:3] == ("shell", "pm", "path"):
            return "package:/data/app/~~random/com.demo.app-id/base.apk"
        if args[:2] == ("shell", "sha256sum"):
            return "ab" * 32 + "  /data/app/~~random/com.demo.app-id/base.apk"
        assert args == ("logcat", "-d", "--uid=12345", "-v", "epoch", "-t", "1200")
        return f"{time():.3f} 123 123 E App: PIN=123456\n{time() - 1000:.3f} old unrelated log"

    monkeypatch.setattr(ReadOnlyAndroid, "_read", read)
    result = ReadOnlyAndroid(Path("adb")).collect(task())
    assert result["error_code"] is None and len(result["evidence"]) == 2
    assert "123456" not in json.dumps(result) and "old unrelated" not in json.dumps(result)
    assert all(serial == "emulator-5554" for serial, _ in calls)
    assert all(
        not {"install", "uninstall", "reboot", "am", "-c"}.intersection(args) for _, args in calls
    )


def test_collector_offline_shared_uid_and_empty_logs(monkeypatch):
    def offline(*args):
        raise RuntimeError("offline")

    monkeypatch.setattr(ReadOnlyAndroid, "_read", offline)
    assert ReadOnlyAndroid(Path("adb")).collect(task())["error_code"] == "EMULATOR_UNAVAILABLE"
    for packages in ("package:com.demo.app\npackage:other.app", "package:com.demo.app"):

        def read(self, serial, *args, packages=packages):
            if args == ("get-state",):
                return "device"
            if args[-1] == "sys.boot_completed":
                return "1"
            if args[-1] == "ro.build.version.sdk":
                return "35"
            if args[:3] == ("shell", "dumpsys", "package"):
                return "userId=12345 versionCode=2"
            if args[:3] == ("shell", "pm", "list"):
                return packages
            return ""

        monkeypatch.setattr(ReadOnlyAndroid, "_read", read)
        result = ReadOnlyAndroid(Path("adb")).collect(task())
        assert result["error_code"] == "LOGS_UNAVAILABLE"
        assert [e["kind"] for e in result["evidence"]] == ["DEVICE"]


def test_collector_rejects_injected_target():
    for field in ("serial", "package_name"):
        values = task()
        values[field] = "evil; reboot"
        with pytest.raises(ValueError):
            ReadOnlyAndroid(Path("adb")).collect(values)
    assert "test@example.test" not in safe_text("email=test@example.test")
