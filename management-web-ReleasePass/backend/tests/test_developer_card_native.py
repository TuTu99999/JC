"""Real isolated NVMs: Developer and Approver operate concurrently on distinct ports."""

import json
import shutil
import socket
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from test_approvals import approval_setup, auth  # noqa: F401
from test_oracle_native import CARD_ROOT, native_card  # noqa: F401

pytestmark = pytest.mark.skipif(not CARD_ROOT, reason="Native Oracle opt-in")


@pytest.mark.parametrize("native_card", ["blank"], indirect=True)
def test_two_roles_have_separate_simulators_and_persistent_serials(native_card, tmp_path):  # noqa: F811
    from tools.oracle_bridge.card_slots import CardSlots
    from tools.oracle_bridge.monitor import TraceBuffer
    from tools.oracle_bridge.runtime_pool import RuntimePool

    n = native_card
    app, bridge, backend = n["app"], n["bridge"], n["backend"]
    directory = TemporaryDirectory(prefix="pool-", dir=Path(CARD_ROOT) / "build")
    slot_root = Path(directory.name)
    cap = slot_root / "build/card-unlimited/releasepass/card/javacard/card.cap"
    cap.parent.mkdir(parents=True)
    shutil.copyfile(n["runtime"].cap, cap)
    slots = CardSlots(slot_root, app)
    app.state.card_slots = slots
    app.state.pool_data_dir = n["runtime"].data_dir.parent / "bridge"
    pool = RuntimePool(slots, backend, TraceBuffer())
    app.state.runtime_pool = pool
    admin = n["admin"]
    created = backend.post(
        "/users",
        headers=admin,
        json={"username": "new_developer", "password": "new-developer-pass"},
    )
    assert created.status_code == 200, created.text
    project = backend.get("/me", headers=n["owner"]).json()["memberships"][0]["project_id"]
    assigned = backend.post(
        f"/projects/{project}/members",
        headers=admin,
        json={"user_id": created.json()["id"], "role": "DEVELOPER"},
    )
    assert assigned.status_code == 200, assigned.text
    login = backend.post(
        "/auth/login", json={"username": "new_developer", "password": "new-developer-pass"}
    )
    assert login.status_code == 200, login.text
    developer = {
        "Authorization": "Bearer " + login.json()["token"],
        "Idempotency-Key": "developer-card-test",
    }
    owners = [developer, n["owner"]]
    cards = []
    slot_ids = []

    def call(method, path, headers, body=None):
        response = bridge.request(
            method,
            "/card-console/" + path,
            headers=headers,
            **({"json": body} if body is not None else {}),
        )
        assert response.status_code == 200, (path, response.text)
        return response.json()["result"] if path.startswith("bridge/") else response.json()

    try:
        for index, owner in enumerate(owners):
            user = backend.get("/oracle/me", headers=owner).json()
            slot = str(uuid4())
            slot_ids.append(slot)
            slots.create(slot, f"Isolated role {index}", "test-admin")
            call("POST", "virtual-cards/select", admin, {"slot_id": slot})
            reader = call("GET", "bridge/readers", admin)["readers"][0]
            call("POST", "bridge/connect", admin, {"reader": reader})
            enrollment = call("POST", "bridge/enrollments/prepare", admin, {"user_id": user["id"]})
            issued = call(
                "POST",
                "bridge/enrollments/personalize",
                admin,
                {
                    "enrollment_id": enrollment["id"],
                    "pin": "123456",
                    "profile": {
                        "display_name": f"Test {index}",
                        "employee_code": f"TEST{index}",
                        "email": "",
                        "department": "Lab",
                        "job_title": "Developer" if index == 0 else "Approver",
                    },
                },
            )
            cards.append(issued["id"])
            call("POST", "bridge/disconnect", admin)
            result = call("POST", "connection/connect", owner, {"card_id": issued["id"]})
            assert result["card_id"] == issued["id"]
            if user["card_activation_required"]:
                assert call("POST", "bridge/verify-pin", owner, {"pin": "111111"})[
                    "pin_change_required"
                ]
                call("POST", "bridge/change-pin", owner, {"old_pin": "111111", "new_pin": "123456"})
                call("POST", "connection/connect", owner, {"card_id": issued["id"]})
            assert call("POST", "bridge/verify-pin", owner, {"pin": "123456"})["verified"]

        catalog = json.loads(slots.catalog.read_text())
        ports = [s["simulator_port"] for s in catalog["slots"]]
        assert len(set(ports)) == 2 and 19001 <= ports[0] < ports[1] <= 65535
        assert catalog["last_simulator_port"] == ports[-1]
        assert len(set(cards)) == 2
        assert cards[0].startswith("RP-") and int(cards[1][-4:]) == int(cards[0][-4:]) + 1
        vm_pids = []
        images = []
        for index, (owner, card_id) in enumerate(zip(owners, cards, strict=True)):
            registered = backend.get("/me/cards", headers=owner)
            assert registered.status_code == 200
            assert [row["id"] for row in registered.json() if row["status"] == "ACTIVE"] == [
                card_id
            ]
            runtime, target = pool.instances[slot_ids[index]]
            assert runtime.port == ports[index] and runtime.process.poll() is None
            assert pool.target(owner["Authorization"]) is target
            vm_pids.append(runtime.process.pid)
            images.append(runtime.image.resolve())
            assert call("GET", "connection/status", owner)["card_id"] == card_id
            assert (
                call("GET", "bridge/profile", owner)["profile"]["employee_code"] == f"TEST{index}"
            )
        assert len(set(vm_pids)) == 2 and len(set(images)) == 2

        # Start both connections together, rather than only keeping two sequential opens alive.
        for owner in owners:
            call("POST", "release", owner)

        def connect_in_parallel(index):
            result = call("POST", "connection/connect", owners[index], {"card_id": cards[index]})
            assert call("POST", "bridge/verify-pin", owners[index], {"pin": "123456"})["verified"]
            return result["card_id"]

        with ThreadPoolExecutor(max_workers=2) as workers:
            assert list(workers.map(connect_in_parallel, range(2))) == cards

        def read_in_parallel(index):
            owner = owners[index % 2]
            return call("GET", "bridge/profile", owner)["profile"]["employee_code"]

        with ThreadPoolExecutor(max_workers=2) as workers:
            assert list(workers.map(read_in_parallel, range(8))) == ["TEST0", "TEST1"] * 4

        # Disconnect each role in turn and require a real APDU read from the other card.
        for disconnected, survivor in ((0, 1), (1, 0)):
            call("POST", "release", owners[disconnected])
            assert not call("GET", "connection/status", owners[disconnected])["connected"]
            assert call("GET", "connection/status", owners[survivor])["card_id"] == cards[survivor]
            assert (
                call("GET", "bridge/profile", owners[survivor])["profile"]["employee_code"]
                == f"TEST{survivor}"
            )
            assert connect_in_parallel(disconnected) == cards[disconnected]
        forbidden = bridge.post(
            "/card-console/connection/connect", headers=developer, json={"card_id": cards[1]}
        )
        assert forbidden.status_code == 403
        assert (
            bridge.post(
                "/card-console/bridge/decisions/sign", headers=developer, json={}
            ).status_code
            == 403
        )
        # PIN modification remains local and must survive independent VM restart.
        call("POST", "bridge/change-pin", developer, {"old_pin": "123456", "new_pin": "654321"})
        call("POST", "bridge/verify-pin", developer, {"pin": "654321"})
        call("POST", "release", developer)
        assert call("GET", "connection/status", n["owner"])["connected"]
        call("POST", "release", n["owner"])
        pool.close()
        # New pool reads persisted ports/NVM, not a new card or new PIN.
        for owner, card_id in zip(owners, cards, strict=True):
            assert (
                call("POST", "connection/connect", owner, {"card_id": card_id})["card_id"]
                == card_id
            )
        call("POST", "bridge/verify-pin", developer, {"pin": "654321"})
        for _ in range(3):
            failed = bridge.post(
                "/card-console/bridge/verify-pin", headers=developer, json={"pin": "000000"}
            )
            assert failed.status_code != 200
        assert (
            bridge.post(
                "/card-console/bridge/verify-pin", headers=developer, json={"pin": "654321"}
            ).status_code
            != 200
        )
        # Locking this Developer's card cannot change the Approver's retry counter.
        assert call("POST", "bridge/verify-pin", n["owner"], {"pin": "123456"})["verified"]
        assert [
            s["simulator_port"] for s in json.loads(slots.catalog.read_text())["slots"]
        ] == ports
        call("POST", "release", developer)
        recovery = backend.post(
            f"/oracle/cards/{cards[0]}/pin-recovery-requests",
            headers=developer | {"Idempotency-Key": str(uuid4())},
            json={"reason": "Developer locked PIN"},
        )
        assert recovery.status_code == 200, recovery.text
        rid = recovery.json()["id"]
        decision = backend.post(
            f"/oracle/pin-recovery-requests/{rid}/decision",
            headers=admin | {"Idempotency-Key": str(uuid4())},
            json={"expected_version": 1, "approve": True},
        )
        assert decision.status_code == 200, decision.text
        opened = backend.post(
            f"/oracle/pin-recovery-requests/{rid}/open",
            headers=developer | {"Idempotency-Key": str(uuid4())},
            json={},
        )
        assert opened.status_code == 200, opened.text
        call("POST", "connection/connect", developer, {"card_id": cards[0]})
        assert call(
            "POST",
            "pin-reset",
            developer,
            {"operation_id": opened.json()["id"], "pin": "112233", "restart": True},
        )["reset"]
        call("POST", "connection/connect", developer, {"card_id": cards[0]})
        assert call("POST", "bridge/verify-pin", developer, {"pin": "112233"})["verified"]
        assert call("GET", "bridge/profile", developer)["profile"]["employee_code"] == "TEST0"
        assert call("GET", "connection/status", n["owner"])["connected"]

        # A real foreign listener occupies the saved port after only this VM stops.
        profile_before = call("GET", "bridge/profile", developer)
        keys_before = backend.get(f"/cards/{cards[0]}/keys", headers=developer)
        assert keys_before.status_code == 200
        old_runtime, old_target = pool.instances[slot_ids[0]]
        old_port, old_image = old_runtime.port, old_runtime.image.resolve()
        call("POST", "release", developer)
        old_target.state.close_card()
        old_runtime.stop()
        del pool.instances[slot_ids[0]]
        with socket.socket() as occupied:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                occupied.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            occupied.bind(("127.0.0.1", old_port))
            occupied.listen()
            result = call("POST", "connection/connect", developer, {"card_id": cards[0]})
            assert result["card_id"] == cards[0]
            moved_runtime, _ = pool.instances[slot_ids[0]]
            assert moved_runtime.port > max(ports)
            assert moved_runtime.image.resolve() == old_image
            assert call("POST", "bridge/verify-pin", developer, {"pin": "112233"})["verified"]
            assert call("GET", "bridge/profile", developer) == profile_before
            keys_after = backend.get(f"/cards/{cards[0]}/keys", headers=developer)
            assert keys_after.status_code == 200 and keys_after.json() == keys_before.json()
            assert call("GET", "connection/status", n["owner"])["card_id"] == cards[1]
            assert call("GET", "bridge/profile", n["owner"])["profile"]["employee_code"] == "TEST1"
            saved = json.loads(slots.catalog.read_text())
            assert saved["slots"][0]["simulator_port"] == moved_runtime.port
            assert saved["last_simulator_port"] == moved_runtime.port
            collision_ports = {"occupied": old_port, "reassigned": moved_runtime.port}
        # Once the other program releases the old port, reconnect keeps the new saved port.
        call("POST", "release", developer)
        call("POST", "connection/connect", developer, {"card_id": cards[0]})
        assert pool.instances[slot_ids[0]][0].port == collision_ports["reassigned"]
        assert call("POST", "bridge/verify-pin", developer, {"pin": "112233"})["verified"]
        assert call("GET", "bridge/profile", developer) == profile_before
        print(
            json.dumps(
                {
                    "test_only": True,
                    "card_ids": cards,
                    "oracle_simulator_ports": ports,
                    "parallel_reads": 8,
                    "parallel_connects": 2,
                    "separate_vm_processes": vm_pids,
                    "disconnect_isolated_both_directions": True,
                    "one_active_card_per_account": True,
                    "pin_lock_isolated": True,
                    "port_collision": collision_ports,
                    "collision_preserves_card_pin_profile_and_public_key": True,
                }
            )
        )
    finally:
        pool.close()
        directory.cleanup()
