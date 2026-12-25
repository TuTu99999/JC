"""Return the current backend database password to pgAdmin's password command."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy.engine import make_url  # noqa: E402

from app.config import Settings  # noqa: E402

if __name__ == "__main__":
    password = make_url(Settings().database_url).password
    if not password:
        raise SystemExit("The current backend has no database password configured.")
    # pgAdmin consumes stdout; never run this directly in a visible console.
    sys.stdout.write(password)
