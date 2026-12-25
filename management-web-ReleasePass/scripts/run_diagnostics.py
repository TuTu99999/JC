"""Absolute-path supervisor entrypoint; imports stay inside this checkout."""

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "backend")]

parser = argparse.ArgumentParser()
parser.add_argument("component", choices=["worker", "collector"])
parser.add_argument("--card-root", type=Path, default=Path("D:/JavaCard"))
args = parser.parse_args()
if args.component == "worker":
    from app.diagnostic_worker import main

    main()
else:
    import os

    from tools.diagnostic_collector.__main__ import serve

    sdk = Path(os.environ.get("ANDROID_SDK_ROOT", str(Path.home() / "AppData/Local/Android/Sdk")))
    serve(
        "http://127.0.0.1:8001",
        args.card_root / "data/runner-config.json",
        sdk / "platform-tools/adb.exe",
    )
