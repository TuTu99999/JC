"""Run independently of HTTP/browser lifetime; jobs and leases live in PostgreSQL."""

import logging
from time import sleep

from app.config import Settings
from app.db import make_engine
from app.errors import ApiError
from app.services.diagnostics.orchestrator import run_once


def main() -> None:
    settings = Settings()
    engine = make_engine(settings)
    try:
        while True:
            try:
                if settings.diagnostics_enabled:
                    run_once(engine, settings)
            except ApiError:
                pass  # Maintenance temporarily suspends all investigation writes.
            except Exception as exc:
                logging.error("diagnostic worker failed type=%s", type(exc).__name__)
            sleep(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
