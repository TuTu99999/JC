"""One-time conversion of an existing Windows key; never generates a new key.

The running backend only needs a hex key file or AUDIT_KEY after this conversion.
No database, card, or old key file is modified. Never print key material.
"""

import argparse
import csv
import ctypes
import io
import json
import os
import subprocess
import sys
from ctypes import wintypes
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))


def legacy_windows_key(path: Path) -> bytes:
    """Only the one-time migration, not the backend, imports Windows APIs."""
    if os.name != "nt":
        raise RuntimeError("Convert the old key on its original Windows account first")

    class Blob(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    value = path.read_bytes()
    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt.CryptUnprotectData.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not crypt.CryptUnprotectData(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)
    ):
        raise RuntimeError("Existing protected key unavailable")
    try:
        return ctypes.string_at(output.data, output.length)
    finally:
        kernel.LocalFree(output.data)


def restrict_directory(directory: Path) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name != "nt":
        directory.chmod(0o700)
        return
    result = subprocess.run(
        ["whoami", "/user", "/fo", "csv", "/nh"],
        capture_output=True, text=True, check=True,
    )
    sid = next(csv.reader(io.StringIO(result.stdout)))[-1].strip()
    if not sid.startswith("S-1-"):
        raise RuntimeError("Cannot identify service account")
    result = subprocess.run(
        ["icacls", str(directory), "/inheritance:r", "/grant:r", f"*{sid}:(OI)(CI)F"],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise RuntimeError("Cannot restrict persistence key directory")


def main() -> None:
    from app.config import Settings
    from app.security.local_secrets import load_local_secret
    from app.services.oracle_crypto import seal, unseal
    from dotenv import set_key

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    directory = REPO / ".runtime/persistence-secrets"
    destination = directory / "persistence.key"
    if directory.resolve() != REPO.resolve() / ".runtime/persistence-secrets":
        raise RuntimeError("Unexpected persistence key directory")
    if settings.audit_key is not None:
        key = settings.audit_key_bytes
    elif settings.audit_key_file == destination:
        key = load_local_secret(destination)
    elif settings.audit_key_file is not None:
        key = legacy_windows_key(settings.audit_key_file)
    else:
        raise RuntimeError("No existing persistence key configured")
    if len(key) != 32:
        raise RuntimeError("Existing persistence key has invalid size")
    if not args.apply:
        print(json.dumps({"ready": True, "existing_key_preserved": True}))
        return
    restrict_directory(directory)
    if destination.exists():
        if load_local_secret(destination) != key:
            raise RuntimeError("Destination contains a different key; no changes made")
    else:
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as target:
            target.write(key.hex().encode("ascii") + b"\n")
            target.flush()
            os.fsync(target.fileno())
    # Check the existing encryption format remains readable before switching config.
    before = Settings(_env_file=None, audit_key=key.hex())
    after = Settings(_env_file=None, audit_key_file=destination)
    probe = seal(before, "migration", "key-preservation", {"verified": True})
    if unseal(after, "migration", "key-preservation", probe) != {"verified": True}:
        raise RuntimeError("Persistence key verification failed")
    config_path = REPO / "backend/.env"
    set_key(config_path, "AUDIT_KEY_FILE", destination.as_posix())
    set_key(config_path, "AUDIT_KEY", "")
    # A new Settings instance must select the portable key successfully.
    if Settings().audit_key_bytes != key:
        raise RuntimeError("Deployment configuration verification failed")
    print(json.dumps({
        "migrated": True, "existing_key_preserved": True,
        "database_modified": False, "cards_modified": False,
    }))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        # Third party parsing/OS errors must not accidentally include secrets.
        print("Persistence key migration failed; no replacement key was generated", file=sys.stderr)
        sys.exit(1)
