import argparse
import json
import logging
import os
import re
import subprocess
from pathlib import Path
from time import sleep, time
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

import httpx


def safe_text(text: str) -> str:
    text = re.sub(
        r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----",
        "[ĐÃ CHE KHÓA]",
        text,
        flags=re.S,
    )
    text = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[ĐÃ CHE TOKEN]", text)
    text = re.sub(
        r"(?im)((?:authorization|cookie|password|pin|api[_ -]?key|access[_ -]?token|secret)"
        r"[\"']?\s*[:=]\s*)[^\r\n,;}]+",
        r"\1[ĐÃ CHE]",
        text,
    )
    text = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [ĐÃ CHE]", text)
    text = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[ĐÃ CHE KHÓA]", text)
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[ĐÃ CHE EMAIL]", text)
    return text[:65536]


class ReadOnlyAndroid:
    def __init__(self, adb: Path):
        self.adb = adb

    def _read(self, serial: str, *args: str) -> str:
        result = subprocess.run(
            [str(self.adb), "-s", serial, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise RuntimeError("ADB_READ_FAILED")
        return result.stdout

    def collect(self, task: dict[str, Any]) -> dict[str, Any]:
        serial, package = task["serial"], task["package_name"]
        if not re.fullmatch(r"emulator-\d{1,8}", serial) or not re.fullmatch(
            r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", package
        ):
            raise ValueError("COLLECTION_TARGET_INVALID")
        result: dict[str, Any] = {
            "claim_token": task["claim_token"],
            "evidence": [],
            "error_code": None,
        }
        try:
            if self._read(serial, "get-state").strip() != "device":
                raise RuntimeError("DEVICE_OFFLINE")
            if self._read(serial, "shell", "getprop", "sys.boot_completed").strip() != "1":
                raise RuntimeError("DEVICE_BOOTING")
            sdk = self._read(serial, "shell", "getprop", "ro.build.version.sdk").strip()
            details = self._read(serial, "shell", "dumpsys", "package", package)
            uid = re.search(r"\buserId=(\d+)\b", details)
            version = re.search(r"\bversionCode=(\d+)\b", details)
            name = re.search(r"\bversionName=([^\r\n]+)", details)
            observation = {
                "serial": serial,
                "sdk": sdk,
                "package_name": package,
                "version_code": version[1] if version else None,
                "version_name": name[1].strip() if name else None,
                "package_found": uid is not None,
            }
            result["evidence"].append(
                {"kind": "DEVICE", "captured_at": int(time()), "content": json.dumps(observation)}
            )
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            result["error_code"] = "EMULATOR_UNAVAILABLE"
            return result
        try:
            if uid is None:
                raise RuntimeError("PACKAGE_NOT_FOUND")
            if (
                not task["runtime_allowed"]
                or observation["version_code"] != task["expected_version_code"]
            ):
                result["error_code"] = "RUNTIME_CONTEXT_MISMATCH"
                return result
            # Attribute runtime logs only to the exact APK, not another build with the same package.
            installed_path = self._read(serial, "shell", "pm", "path", package).strip()
            match = re.fullmatch(
                r"package:(/data/app/(?:[A-Za-z0-9._~+=-]+/)+base\.apk)", installed_path
            )
            if not match:
                raise RuntimeError("APK_PATH_NOT_VERIFIABLE")
            actual = self._read(serial, "shell", "sha256sum", match[1]).split()[0].lower()
            observation["installed_sha256"] = (
                actual if re.fullmatch(r"[0-9a-f]{64}", actual) else None
            )
            observation["apk_hash_matches_expected"] = actual == task["expected_sha256"]
            result["evidence"][0]["content"] = json.dumps(observation)
            if not observation["apk_hash_matches_expected"]:
                result["error_code"] = "RUNTIME_CONTEXT_MISMATCH"
                return result
            owned = self._read(serial, "shell", "pm", "list", "packages", "--uid", uid[1])
            if {p.strip() for p in owned.splitlines()} != {"package:" + package}:
                raise RuntimeError("SHARED_UID_NOT_SUPPORTED")
            logs = self._read(
                serial, "logcat", "-d", "--uid=" + uid[1], "-v", "epoch", "-t", "1200"
            )
            lines = []
            for line in logs.splitlines():
                timestamp = re.match(r"\s*(\d{9,}\.\d+)\s", line)
                if timestamp and task["window_start"] <= float(timestamp[1]) <= task["window_end"]:
                    lines.append(line)
            if not lines:
                raise RuntimeError("NO_LOGS_IN_WINDOW")
            result["evidence"].append(
                {
                    "kind": "RUNTIME_LOGS",
                    "captured_at": int(time()),
                    "content": safe_text("\n".join(lines)),
                }
            )
        except (OSError, RuntimeError, IndexError, subprocess.TimeoutExpired):
            result["error_code"] = "LOGS_UNAVAILABLE"
        return result


def serve(backend: str, config_file: Path, adb: Path) -> None:
    target = urlparse(backend)
    if target.scheme != "http" or target.hostname not in ("127.0.0.1", "localhost"):
        raise ValueError("Collector backend must be loopback HTTP")
    android = ReadOnlyAndroid(adb)
    while True:
        try:
            config = json.loads(config_file.read_text(encoding="utf-8-sig"))
            with httpx.Client(
                base_url=backend,
                headers={"X-Runner-Token": config["token"]},
                timeout=8,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = client.post(
                    "/runner/diagnostic-tasks/claim", headers={"Idempotency-Key": str(uuid4())}
                )
                response.raise_for_status()
                task = response.json()
                if task:
                    result = android.collect(task)
                    intent = str(uuid4())
                    for attempt in range(2):
                        try:
                            saved = client.post(
                                f"/runner/diagnostic-tasks/{task['id']}/finish",
                                json=result,
                                headers={"Idempotency-Key": intent},
                            )
                            saved.raise_for_status()
                            break
                        except httpx.TransportError:
                            if attempt:
                                raise
        except (OSError, ValueError, KeyError, httpx.HTTPError, RuntimeError):
            # Only categories; no token, raw log or external response is printed.
            logging.debug("diagnostic collector unavailable")
        sleep(1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", default="http://127.0.0.1:8001")
    parser.add_argument("--runner-config", type=Path, required=True)
    sdk = Path(os.environ.get("ANDROID_SDK_ROOT", str(Path.home() / "AppData/Local/Android/Sdk")))
    parser.add_argument(
        "--adb",
        type=Path,
        default=sdk / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb"),
    )
    args = parser.parse_args()
    serve(args.backend, args.runner_config, args.adb)


if __name__ == "__main__":
    main()
