"""Back up both original and integration databases until production cutover.

The archived backend is required to read the untouched legacy schema. The current
backend backs up the upgraded clone. Both archives include quiesced Oracle NVM.
The existing 21h Windows task can run this without Codex being open.
"""

import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT = REPO.parent
ARCHIVE = ROOT / "build/befe-before-main-20261211/source"


def listening(port):
    with socket.socket() as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--due", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sources = [ARCHIVE, REPO]
    for source in sources:
        for required in (
            "backend/.env",
            "scripts/backup_original_stack.py",
            ".runtime/cutover.json",
        ):
            if not (source / required).is_file():
                raise RuntimeError("Backup source missing: " + str(source / required))
    if args.check:
        print(
            json.dumps(
                {
                    "sources": [str(x) for x in sources],
                    "schedule": "21:00 Asia/Saigon",
                    "status": "ready",
                }
            )
        )
        return
    was_bridge = listening(8766)
    log_directory = REPO / ".runtime"
    try:
        if was_bridge:
            (log_directory / "bridge.stop.request").write_text(
                "consistent transition backup"
            )
            deadline = time.monotonic() + 310
            while listening(8766):
                if time.monotonic() >= deadline:
                    raise RuntimeError("Bridge did not drain; no NVM snapshot taken")
                time.sleep(0.25)
        for index, source in enumerate(sources):
            command = [
                str(Path(sys.executable).with_name("python.exe")),
                "-B",
                "-E",
                str(source / "scripts/backup_original_stack.py"),
            ]
            if args.due:
                command.append("--due")
            if source == REPO:
                command.extend(["--archive-group", "integration"])
            with (log_directory / f"transition-backup-{index}.log").open("wb") as log:
                result = subprocess.run(
                    command,
                    check=False,
                    cwd=source / "backend",
                    stdout=log,
                    stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            if result.returncode:
                raise RuntimeError(
                    f"Backup {index} failed; inspect transition-backup-{index}.log"
                )
    finally:
        if was_bridge:
            with (log_directory / "transition-backup-resume.log").open("wb") as log:
                result = subprocess.run(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(REPO / "scripts/start-oracle-demo.ps1"),
                    ],
                    check=False,
                    cwd=REPO,
                    stdout=log,
                    stderr=log,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=120,
                )
            if result.returncode:
                raise RuntimeError(
                    "Backup resume failed; inspect transition-backup-resume.log"
                )
    print(
        json.dumps(
            {
                "status": "ok",
                "databases": ["original", "integration-clone"],
                "oracle_nvm": True,
            }
        )
    )


if __name__ == "__main__":
    main()
