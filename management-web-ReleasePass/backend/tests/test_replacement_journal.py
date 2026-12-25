import json

import pytest
from cryptography.exceptions import InvalidTag
from scripts.replace_pin_salt_cards import load_journal, save_journal
from tools.oracle_bridge.card_replacement import CardReplacement, ReplacementError


def test_export_journal_is_encrypted_and_bound_to_source_card(tmp_path):
    path = tmp_path / "RP-2026A-0001.enc"
    key = bytes.fromhex("a5" * 32)
    job = {"export": {"profile": {"display_name": "Private name"}}, "old_retired": False}
    save_journal(path, job, key)
    assert b"Private name" not in path.read_bytes()
    assert load_journal(path, key) == job
    moved = tmp_path / "RP-2026A-0002.enc"
    moved.write_bytes(path.read_bytes())
    with pytest.raises(InvalidTag):
        load_journal(moved, key)


def test_legacy_admin_pin_journal_is_never_replayed():
    operation = CardReplacement(None, None, {}, {}, {"new_pin": "123456"}, lambda _: None)
    with pytest.raises(ReplacementError, match="manual review"):
        operation.run()


def test_local_pin_body_does_not_leave_an_offline_guessable_hash_in_journal():
    class Response:
        status_code = 200
        content = b"{}"

        def json(self):
            return {"result": {}}

    class Bridge:
        def request(self, *args, **kwargs):
            return Response()

    bridge = Bridge()
    snapshots = []
    job = {}
    operation = CardReplacement(
        None, bridge, {}, {}, job, lambda saved: snapshots.append(json.dumps(saved))
    )
    operation.local("POST", "bridge/verify-pin", {"pin": "123456"})
    assert "123456" not in json.dumps(snapshots)
    assert list(job["request_keys"]) == ["ownerPOST/card-console/bridge/verify-pin"]
