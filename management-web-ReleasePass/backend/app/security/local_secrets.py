"""Read a deployment-supplied AES key without an OS-specific key store."""

import os
import stat
from pathlib import Path


def load_local_secret(path: Path) -> bytes:
    try:
        with path.open("rb") as source:
            metadata = os.fstat(source.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 128:
                raise ValueError
            if os.name != "nt" and stat.S_IMODE(metadata.st_mode) & 0o077:
                raise ValueError
            value = source.read(129).strip()
        if len(value) != 64 or any(c not in b"0123456789abcdefABCDEF" for c in value):
            raise ValueError
        return bytes.fromhex(value.decode("ascii"))
    except (OSError, ValueError):
        # Do not expose key material, paths, or a parser's input in errors.
        raise RuntimeError("Persistence key file unavailable or invalid") from None
