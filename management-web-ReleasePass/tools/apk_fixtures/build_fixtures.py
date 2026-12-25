"""Build the three test APKs used by backend tests (dev/test only).

Output: backend/tests/fixtures/apk/
  app-v1.apk        com.releasepass.demo, versionCode 1, signed with key "main"
  app-v2.apk        same package + key, versionCode 2, permissions changed
  app-otherkey.apk  same package, versionCode 2, signed with key "other"

Needs the Android SDK (aapt2, zipalign, apksigner from build-tools, android.jar
from platforms) and a JDK (keytool, java). Run from anywhere:
    python tools/apk_fixtures/build_fixtures.py
Keystores are created once in tools/apk_fixtures/keys/ and reused so the
certificate SHA-256 values stay stable between runs.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
KEYS_DIR = HERE / "keys"
OUT_DIR = ROOT / "backend" / "tests" / "fixtures" / "apk"

PACKAGE = "com.releasepass.demo"
# Test-only keystore password; these keys sign throwaway fixture APKs and must
# never be used for anything real.
STORE_PASS = "releasepass-test-only"

FIXTURES = [
    {
        "file": "app-v1.apk",
        "key": "main",
        "version_code": 1,
        "version_name": "1.0.0",
        "label": "ReleasePass Demo v1",
        "permissions": [
            "android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE",
            "android.permission.VIBRATE",
        ],
    },
    {
        "file": "app-v2.apk",
        "key": "main",
        "version_code": 2,
        "version_name": "1.1.0",
        "label": "ReleasePass Demo v2",
        "permissions": [
            "android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE",
            "android.permission.CAMERA",
            "android.permission.ACCESS_FINE_LOCATION",
        ],
    },
    {
        "file": "app-otherkey.apk",
        "key": "other",
        "version_code": 2,
        "version_name": "1.1.0-otherkey",
        "label": "ReleasePass Demo (other key)",
        "permissions": [
            "android.permission.INTERNET",
            "android.permission.ACCESS_NETWORK_STATE",
            "android.permission.VIBRATE",
        ],
    },
]


def sdk_dir() -> Path:
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(var):
            return Path(os.environ[var])
    return Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk"


def latest(path: Path) -> Path:
    items = sorted(p for p in path.iterdir() if p.is_dir())
    if not items:
        sys.exit(f"Nothing found in {path}")
    return items[-1]


def tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        for cand in (Path(java_home) / "bin" / name, Path(java_home) / "bin" / f"{name}.exe"):
            if cand.exists():
                return str(cand)
    sys.exit(f"Cannot find {name}; install a JDK or set JAVA_HOME")


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"Command failed: {' '.join(cmd)}\n{result.stdout}\n{result.stderr}")


def ensure_key(name: str) -> Path:
    KEYS_DIR.mkdir(parents=True, exist_ok=True)
    ks = KEYS_DIR / f"{name}.p12"
    if not ks.exists():
        run([
            tool("keytool"), "-genkeypair", "-keystore", str(ks), "-storetype", "PKCS12",
            "-storepass", STORE_PASS, "-keypass", STORE_PASS, "-alias", name,
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
            "-dname", f"CN=ReleasePass Test {name}, O=ReleasePass Test, C=VN",
        ])
    return ks


def manifest(fx: dict) -> str:
    perms = "\n".join(f'    <uses-permission android:name="{p}" />' for p in fx["permissions"])
    return f"""<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{PACKAGE}">
{perms}
    <application android:label="{fx['label']}" android:hasCode="false" />
</manifest>
"""


def main() -> None:
    sdk = sdk_dir()
    build_tools = latest(sdk / "build-tools")
    platform = latest(sdk / "platforms")
    android_jar = platform / "android.jar"
    ext = ".exe" if os.name == "nt" else ""
    aapt2 = build_tools / f"aapt2{ext}"
    zipalign = build_tools / f"zipalign{ext}"
    apksigner_jar = build_tools / "lib" / "apksigner.jar"
    java = tool("java")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = []
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        for fx in FIXTURES:
            ks = ensure_key(fx["key"])
            mf = tmpdir / f"{fx['file']}.xml"
            mf.write_text(manifest(fx), encoding="utf-8")
            unsigned = tmpdir / f"{fx['file']}.unsigned"
            aligned = tmpdir / f"{fx['file']}.aligned"
            out = OUT_DIR / fx["file"]
            run([
                str(aapt2), "link", "-o", str(unsigned), "--manifest", str(mf),
                "-I", str(android_jar), "--min-sdk-version", "24", "--target-sdk-version", "35",
                "--version-code", str(fx["version_code"]), "--version-name", fx["version_name"],
            ])
            run([str(zipalign), "-f", "-p", "4", str(unsigned), str(aligned)])
            run([
                java, "-jar", str(apksigner_jar), "sign", "--ks", str(ks), "--ks-type", "PKCS12",
                "--ks-pass", f"pass:{STORE_PASS}", "--ks-key-alias", fx["key"],
                "--v4-signing-enabled", "false",
                "--out", str(out), str(aligned),
            ])
            run([java, "-jar", str(apksigner_jar), "verify", str(out)])
            cert = subprocess.run(
                [java, "-jar", str(apksigner_jar), "verify", "--print-certs", str(out)],
                capture_output=True, text=True, check=True,
            ).stdout
            cert_sha = next(
                line.split(":", 1)[1].strip()
                for line in cert.splitlines()
                if "certificate SHA-256 digest" in line
            )
            summary.append({
                "file": fx["file"],
                "package_name": PACKAGE,
                "version_code": str(fx["version_code"]),
                "version_name": fx["version_name"],
                "signing_key": fx["key"],
                "certificate_sha256": cert_sha,
                "permissions": fx["permissions"],
                "size": out.stat().st_size,
                "sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            })
    (OUT_DIR / "fixtures.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for s in summary:
        cert, digest = s["certificate_sha256"][:16], s["sha256"][:16]
        print(f"{s['file']}: v{s['version_code']} cert={cert}... sha256={digest}...")


if __name__ == "__main__":
    main()
