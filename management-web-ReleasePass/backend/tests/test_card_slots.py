import hashlib
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from test_card_console import console
from tools.oracle_bridge.card_slots import PORT_POLICY, CardSlots


class FakeRuntime:
    instances = []
    fail = None

    def __init__(self, directory, port, cap_path):
        self.directory, self.port, self.cap = directory, port, cap_path
        self.stopped = False
        self.instances.append(self)

    def start(self, create=False):
        if self.fail == self.directory.name:
            raise RuntimeError("Failed to start test runtime")
        image = self.directory / "card.nvm"
        if not image.exists():
            assert create
            image.write_bytes(b"NEW BLANK IMAGE " + self.directory.name.encode())

    def stop(self):
        self.stopped = True


def manager(tmp_path):
    cap = tmp_path / "build/card-unlimited/releasepass/card/javacard/card.cap"
    cap.parent.mkdir(parents=True)
    cap.write_bytes(b"TEST CAP")
    original = tmp_path / "data/oracle-card/card.nvm"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"ORIGINAL IDENTITY AND KEYS")
    state = SimpleNamespace(bridge={"login": None}, card_lock=threading.RLock())
    state.close_card = lambda: state.bridge.update(login=None)
    # Fake holder is always mid-operation; idle takeover is covered by the native bridge test.
    state.held_by_other = lambda digest, user_id=None: (
        bool(state.bridge["login"]) and state.bridge["login"] != digest
    )
    slots = CardSlots(tmp_path, SimpleNamespace(state=state), FakeRuntime)
    actions = []
    slots._original = actions.append
    return slots, original, actions


def test_ports_increase_from_19001_and_survive_catalog_reload(tmp_path, monkeypatch):
    slots, _, _ = manager(tmp_path)
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: True))
    first, second, third = (str(uuid4()) for _ in range(3))
    slots.create(first, "Developer", "admin")
    slots.create(second, "Approver", "admin")
    assert [s["simulator_port"] for s in slots.list()["slots"][1:]] == [19001, 19002]
    reloaded = CardSlots(tmp_path, slots.app, FakeRuntime)
    reloaded.create(third, "Next owner", "admin")
    assert [s["simulator_port"] for s in reloaded.list()["slots"][1:]] == [19001, 19002, 19003]
    assert reloaded._load()["last_simulator_port"] == 19003
    # Idempotent creation cannot allocate another port or move the counter.
    reloaded.create(first, "Developer", "admin")
    assert reloaded._load()["last_simulator_port"] == 19003


def test_ports_skip_busy_and_remember_skipped_numbers(tmp_path, monkeypatch):
    slots, _, _ = manager(tmp_path)
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: port != 19001))
    slots.create(str(uuid4()), "First", "admin")
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: True))
    slots.create(str(uuid4()), "Second", "admin")
    assert [s["simulator_port"] for s in slots.list()["slots"][1:]] == [19002, 19003]
    data = slots._load()
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: port != 19002))
    assert slots.reserve_port(data, data["slots"][0]) == 19004
    assert slots._load()["last_simulator_port"] == 19004


def test_port_probe_rejects_an_actual_listener():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        assert not CardSlots._port_available(listener.getsockname()[1])


def test_new_cards_use_envelope_cap_without_replacing_existing_card_files(tmp_path, monkeypatch):
    slots, _, _ = manager(tmp_path)
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: True))
    source = tmp_path / "build/card-unlimited/releasepass/card/javacard/card.cap"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"ENVELOPE CANDIDATE")
    first, second = str(uuid4()), str(uuid4())
    slots.create(first, "First", "admin")
    before = (slots._path(first) / "card.nvm").read_bytes()
    source.write_bytes(b"NEXT ENVELOPE CANDIDATE")
    slots.create(first, "First", "admin")
    slots.create(second, "Second", "admin")
    assert (slots._path(first) / "card.cap").read_bytes() == b"ENVELOPE CANDIDATE"
    assert (slots._path(first) / "card.nvm").read_bytes() == before
    assert (slots._path(second) / "card.cap").read_bytes() == b"NEXT ENVELOPE CANDIDATE"


def test_ports_migrate_legacy_assignments_and_preserve_images(tmp_path, monkeypatch):
    slots, original, _ = manager(tmp_path)
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: True))
    ids = [str(uuid4()), str(uuid4())]
    for index, slot_id in enumerate(ids):
        slots.create(slot_id, str(index), "admin")
    before = [(slots._path(slot_id) / "card.nvm").read_bytes() for slot_id in ids]
    data = slots._load()
    data.pop("last_simulator_port")
    data.pop("port_policy")
    for index, item in enumerate(data["slots"]):
        item.pop("port_policy")
        item["simulator_port"] = 55000 + index
    slots._save(data)
    slots.migrate_ports()
    assert [s["simulator_port"] for s in slots.list()["slots"][1:]] == [19001, 19002]
    assert all(s["port_policy"] == PORT_POLICY for s in slots._load()["slots"])
    slots.migrate_ports()
    assert slots._load()["last_simulator_port"] == 19002
    assert [(slots._path(slot_id) / "card.nvm").read_bytes() for slot_id in ids] == before
    assert original.read_bytes() == b"ORIGINAL IDENTITY AND KEYS"


def test_concurrent_creation_does_not_duplicate_ports(tmp_path, monkeypatch):
    slots, _, _ = manager(tmp_path)
    monkeypatch.setattr(CardSlots, "_port_available", staticmethod(lambda port: True))
    with ThreadPoolExecutor(max_workers=4) as workers:
        list(workers.map(lambda i: slots.create(str(uuid4()), f"Owner {i}", "admin"), range(8)))
    assert [s["simulator_port"] for s in slots.list()["slots"][1:]] == list(range(19001, 19009))


def test_exhausted_port_range_fails_without_wrapping_to_another_range(tmp_path):
    slots, _, _ = manager(tmp_path)
    data = slots._load()
    data["last_simulator_port"] = 65535
    with pytest.raises(HTTPException) as exhausted:
        slots.reserve_port(data, {})
    assert exhausted.value.detail["code"] == "SIMULATOR_PORT_RANGE_EXHAUSTED"


def test_creates_distinct_images_idempotently_and_keeps_original(tmp_path):
    slots, original, actions = manager(tmp_path)
    before = original.read_bytes()
    first, second = str(uuid4()), str(uuid4())
    slots.create(first, "Tu", "admin")
    result = slots.create(first, "Tu", "admin")
    assert len(result["slots"]) == 2 and result["active"] == "original"
    slots.create(second, "Another", "admin")
    assert (
        slots._path(first).joinpath("card.nvm").read_bytes()
        != slots._path(second).joinpath("card.nvm").read_bytes()
    )
    with pytest.raises(HTTPException) as conflict:
        slots.create(first, "Different name", "admin")
    assert conflict.value.status_code == 409
    slots.activate(first, "Bearer admin")
    assert slots.list()["active"] == first and actions == ["stop"]
    slots.activate("original", "Bearer admin")
    assert slots.list()["active"] == "original" and actions == ["stop", "start"]
    assert original.read_bytes() == before


def test_select_rejects_another_session_and_rolls_back_on_start_failure(tmp_path):
    slots, _, actions = manager(tmp_path)
    target = str(uuid4())
    slots.create(target, "Tu", "admin")
    slots.app.state.bridge["login"] = hashlib.sha256(b"Bearer another").hexdigest()
    with pytest.raises(HTTPException) as busy:
        slots.activate(target, "Bearer admin")
    assert busy.value.status_code == 409 and not actions
    slots.app.state.bridge["login"] = None
    FakeRuntime.fail = target
    try:
        with pytest.raises(RuntimeError):
            slots.activate(target, "Bearer admin")
    finally:
        FakeRuntime.fail = None
    assert slots.list()["active"] == "original" and actions == ["stop", "start"]


def test_identity_index_uses_observed_card_and_owner_and_clears_stale_blank(tmp_path):
    slots, _, _ = manager(tmp_path)
    target = str(uuid4())
    slots.create(target, "Tu", "admin")
    slots.activate(target, "Bearer admin")
    slots.observe({"personalized": True, "card_id": "card", "user_id": "owner"})
    assert slots.owned_slot("card", "owner") == target
    with pytest.raises(HTTPException):
        slots.owned_slot("card", "another-owner")
    slots.observe({"personalized": False})
    with pytest.raises(HTTPException):
        slots.owned_slot("card", "owner")
    slots.activate("original", "Bearer admin")
    slots.observe({"personalized": True, "card_id": "original-card", "user_id": "demo"})
    assert slots.owned_slot("original-card", "demo") == "original"


@pytest.mark.parametrize(
    "owner,status,actual,expected",
    [
        ("approver", "ACTIVE", "approver", 200),
        ("someone-else", "ACTIVE", "approver", 403),
        ("approver", "REVOKED", "approver", 409),
        ("approver", "ACTIVE", "someone-else", 409),
    ],
)
def test_connect_own_card_checks_registry_and_rechecks_real_card(owner, status, actual, expected):
    card_id = str(uuid4())
    selected = []
    identity = {"personalized": True, "card_id": card_id, "user_id": actual}
    manager = SimpleNamespace(
        owned_slot=lambda card, user: (
            "owned-image" if (card, user) == (card_id, "approver") else None
        ),
        activate=lambda slot, auth, user_id=None: selected.append((slot, auth)),
        observe=lambda info: None,
    )
    with console(
        inventory={"/cards/" + card_id: {"owner_id": owner, "status": status}},
        bridge_responses={
            "readers": {"readers": ["Oracle Java Card PCSC Reader 0"]},
            "connect": identity,
        },
    ) as (client, _, _, _):
        client.app.state.card_slots = manager
        client.post("/card-console/login", json={"username": "approver", "password": "test"})
        response = client.post(
            "/card-console/connection/connect",
            json={"card_id": card_id},
            headers={"Authorization": "Bearer approver"},
        )
        assert response.status_code == expected, response.text
        assert bool(selected) is (owner == "approver" and status == "ACTIVE")
        if expected == 200:
            assert response.json()["user_id"] == "approver"


@pytest.mark.parametrize(
    "mine,expected",
    [
        ([{"id": "CARD", "status": "ACTIVE"}, {"id": "OLD", "status": "REVOKED"}], 200),
        ([{"id": "OLD", "status": "REVOKED"}], 409),
        ([], 409),
    ],
)
def test_connect_without_card_id_opens_the_callers_single_active_card(mine, expected):
    # The card console has no card picker for cardholders: it must not fall back to the
    # Admin-selected (original) image, which belongs to someone else.
    card_id = str(uuid4())
    mine = [{**row, "id": card_id if row["id"] == "CARD" else str(uuid4())} for row in mine]
    selected = []
    manager = SimpleNamespace(
        owned_slot=lambda card, user: (
            "owned-image" if (card, user) == (card_id, "approver") else None
        ),
        activate=lambda slot, auth, user_id=None: selected.append(slot),
        observe=lambda info: None,
    )
    with console(
        inventory={
            "/me/cards": mine,
            "/cards/" + card_id: {"owner_id": "approver", "status": "ACTIVE"},
        },
        bridge_responses={
            "readers": {"readers": ["Oracle Java Card PCSC Reader 0"]},
            "connect": {"personalized": True, "card_id": card_id, "user_id": "approver"},
        },
    ) as (client, _, _, _):
        client.app.state.card_slots = manager
        client.post("/card-console/login", json={"username": "approver", "password": "test"})
        response = client.post(
            "/card-console/connection/connect",
            json={},
            headers={"Authorization": "Bearer approver"},
        )
        assert response.status_code == expected, response.text
        assert selected == (["owned-image"] if expected == 200 else [])
        if expected == 409:
            assert response.json()["detail"]["code"] == "CARD_IMAGE_NOT_INDEXED"


@pytest.mark.parametrize("username", ["approver", "operator"])
def test_only_admin_can_create_or_switch_slots(username):
    with console() as (client, _, _, _):
        login = client.post("/card-console/login", json={"username": username, "password": "test"})
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        for method, route, body in [
            ("GET", "/card-console/virtual-cards/list", None),
            (
                "POST",
                "/card-console/virtual-cards/create",
                {"operation_id": str(uuid4()), "name": "Test"},
            ),
            ("POST", "/card-console/virtual-cards/select", {"slot_id": "original"}),
        ]:
            assert (
                client.request(
                    method, route, headers=headers, **({"json": body} if body else {})
                ).status_code
                == 403
            )
