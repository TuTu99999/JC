"""Read-only local reader observation. Never connect, select or transmit an APDU."""

from hashlib import sha256
from time import time
from typing import Any

from fastapi import FastAPI, Request
from tools.oracle_bridge.runtime_pool import request_bridge


def install_status(app: FastAPI, identity: Any) -> None:
    @app.get("/card-console/status", include_in_schema=False)
    def status(request: Request) -> dict[str, Any]:
        identity(request)
        result: dict[str, Any] = {
            "bridge": "online",
            "reader": "unknown",
            "checked_at": int(time()),
        }
        lock = getattr(
            request_bridge(app, request.headers.get("authorization", "")).state,
            "card_lock",
            None,
        )
        if lock is None:
            return result | {"reader": "error", "error_code": "READER_UNAVAILABLE"}
        if not lock.acquire(blocking=False):
            return result | {"reader": "busy"}
        try:
            state = request_bridge(
                app, request.headers.get("authorization", "")
            ).state.bridge
            transport = state.get("transport")
            if transport is None:
                return result | {"reader": "error", "error_code": "READER_UNAVAILABLE"}
            readers = [name for name in transport.readers() if "Oracle" in name]
            if not readers:
                return result | {"reader": "missing"}
            selected = getattr(transport, "reader", None)
            same_session = (
                state.get("login")
                == sha256(request.headers.get("authorization", "").encode()).hexdigest()
            )
            reader = "available"
            if state.get("login") and selected in readers:
                reader = "connected" if same_session else "busy"
            return result | {
                "reader": reader,
                "reader_name": selected if selected in readers else readers[0],
            }
        except Exception:
            return result | {"reader": "error", "error_code": "READER_UNAVAILABLE"}
        finally:
            lock.release()
