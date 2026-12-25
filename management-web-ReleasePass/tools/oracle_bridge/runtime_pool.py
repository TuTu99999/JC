"""Independent Oracle VM and bridge state per card; login tokens only route locally."""

import threading
from hashlib import sha256
from typing import Any

from fastapi import HTTPException


def request_bridge(app: Any, authorization: str) -> Any:
    pool = getattr(app.state, "runtime_pool", None)
    return pool.target(authorization) if pool else app


class RuntimePool:
    def __init__(self, slots: Any, backend: Any, trace: Any) -> None:
        self.slots, self.backend, self.trace = slots, backend, trace
        self.lock = threading.RLock()
        self.instances: dict[str, tuple[Any, Any]] = {}
        self.routes: dict[str, str] = {}
        self.slots.migrate_ports()

    def target(self, authorization: str) -> Any:
        with self.lock:
            slot = self.routes.get(sha256(authorization.encode()).hexdigest())
            return self.instances[slot][1] if slot in self.instances else self.slots.app

    def select(self, slot_id: str, authorization: str, user_id: str | None = None) -> dict[str, Any]:
        from releasepass.bridge import create_bridge
        from tools.oracle_bridge import NativeBackendClient, NativeSocketTransport
        from tools.oracle_bridge.monitor import TracedTransport

        digest = sha256(authorization.encode()).hexdigest()
        with self.lock, self.slots.app.state.card_lock:
            data = self.slots._load()
            slot = next((s for s in self.slots.list()["slots"] if s["id"] == slot_id), None)
            if slot is None or slot["status"] != "READY":
                raise HTTPException(409, detail={"code": "VIRTUAL_CARD_NOT_READY"})
            old = self.target(authorization)
            if slot_id == "original":
                target = self.slots.app
                with target.state.card_lock:
                    if target.state.held_by_other(digest, user_id):
                        raise HTTPException(409, detail={"code": "READER_BUSY"})
                    self.slots._original("start")
            else:
                if slot_id not in self.instances:
                    persisted = next(s for s in data["slots"] if s["id"] == slot_id)
                    port = self.slots.reserve_port(data, persisted)
                    runtime = self.slots._runtime(slot_id, port)
                    try:
                        runtime.start()
                        transport = TracedTransport(
                            NativeSocketTransport(runtime),
                            self.trace,
                            "oracle-sdk-socket",
                        )
                        target = create_bridge(
                            data_dir=self.slots.app.state.pool_data_dir,
                            transport=transport,
                            backend_client=NativeBackendClient(self.backend),
                        )
                        target.state.persistent_connections = True
                    except BaseException:
                        runtime.stop()
                        raise
                    self.instances[slot_id] = (runtime, target)
                target = self.instances[slot_id][1]
                with target.state.card_lock:
                    if target.state.held_by_other(digest, user_id):
                        raise HTTPException(409, detail={"code": "READER_BUSY"})
            if old is not target:
                old.state.disconnect_owned(authorization)
            self.routes[digest] = slot_id
            # Selection only changes the caller's route. Other VMs stay running.
            data["active"] = slot_id
            self.slots._save(data)
            return self.slots.list()

    def observe(self, info: dict[str, Any], authorization: str) -> None:
        with self.lock, self.slots.app.state.card_lock:
            slot_id = self.routes.get(sha256(authorization.encode()).hexdigest(), "original")
            data = self.slots._load()
            identity = {
                "card_id": info.get("card_id") if info.get("personalized") else None,
                "owner_user_id": info.get("user_id") if info.get("personalized") else None,
            }
            if slot_id == "original":
                data["original_identity"] = identity
            else:
                next(s for s in data["slots"] if s["id"] == slot_id).update(identity)
            self.slots._save(data)

    def close(self) -> None:
        with self.lock:
            for runtime, target in self.instances.values():
                with target.state.card_lock:
                    target.state.close_card()
                runtime.stop()
            self.instances.clear()
            self.routes.clear()
