import os
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

from app.config import Settings
from app.security.local_secrets import load_local_secret
from app.services.oracle_crypto import seal, unseal


def key_file(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "persistence.key"
    path.write_bytes(data)
    path.chmod(0o600)
    return path


def test_secret_file_and_environment_read_existing_ciphertext(tmp_path: Path) -> None:
    # A deployment move must keep the exact same key and encrypted data.
    key = "ab" * 32
    before = Settings(_env_file=None, audit_key=key)
    after = Settings(
        _env_file=None, audit_key_file=key_file(tmp_path, (key.upper() + "\n").encode())
    )
    payload = {"current": "cd" * 32, "pending": "ef" * 32}
    encrypted = seal(before, "recovery-secret", "card-123", payload)
    assert after.audit_key_bytes == before.audit_key_bytes
    assert unseal(after, "recovery-secret", "card-123", encrypted) == payload
    # A fresh Settings instance models a new process reading the same file.
    restarted = Settings(_env_file=None, audit_key_file=after.audit_key_file)
    assert unseal(restarted, "recovery-secret", "card-123", encrypted) == payload
    with pytest.raises(InvalidTag):
        unseal(after, "recovery-secret", "another-card", encrypted)


@pytest.mark.parametrize("data", [b"", b"01" * 31, b"01" * 33, b"gg" * 32, b"x" * 1000])
def test_invalid_key_never_falls_back_or_exposes_input(tmp_path: Path, data: bytes) -> None:
    path = key_file(tmp_path, data)
    with pytest.raises(RuntimeError, match="^Persistence key file unavailable or invalid$"):
        load_local_secret(path)


def test_missing_key_does_not_generate_replacement(tmp_path: Path) -> None:
    path = tmp_path / "missing"
    with pytest.raises(RuntimeError):
        load_local_secret(path)
    assert not path.exists()


def test_environment_key_needs_no_key_file(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, audit_key="12" * 32, audit_key_file=tmp_path / "missing")
    assert settings.audit_key_bytes == bytes.fromhex("12" * 32)


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions; Windows uses deployment ACLs")
def test_shared_key_file_is_rejected(tmp_path: Path) -> None:
    path = key_file(tmp_path, b"ab" * 32)
    path.chmod(0o644)
    with pytest.raises(RuntimeError):
        load_local_secret(path)
