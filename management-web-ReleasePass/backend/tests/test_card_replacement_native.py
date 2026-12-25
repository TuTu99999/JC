import copy
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_approvals import approval_setup, auth, signing_body  # noqa: F401
from test_oracle_native import native_card, sign  # noqa: F401

pytestmark = pytest.mark.skipif(not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native opt-in")


@pytest.fixture
def slot_root():
    build = (Path(os.environ["RELEASEPASS_CARD_ROOT"]) / "build").resolve()
    # Oracle's Windows simulator requires a short NVM output path.
    with TemporaryDirectory(prefix="replace-", dir=build) as directory:
        target = Path(directory).resolve()
        assert target.is_relative_to(build)
        yield target


@pytest.mark.parametrize("recover,lost_reply", [(False, False), (True, False), (False, True)])
def test_replacement_preserves_data_history_and_restart(
    native_card,  # noqa: F811
    tmp_path,
    slot_root,
    monkeypatch,
    recover,
    lost_reply,  # noqa: F811
):  # noqa: F811
    from tools.oracle_bridge.card_replacement import CardReplacement, ReplacementError
    from tools.oracle_bridge.card_slots import CardSlots
    from tools.oracle_bridge.monitor import TraceBuffer
    from tools.oracle_bridge.runtime_pool import RuntimePool

    n = native_card
    decision = sign(n)
    old_id = n["card_id"]
    old_keys = n["backend"].get(f"/cards/{old_id}/keys", headers=n["owner"]).json()
    original_nvm = n["runtime"].data_dir / "card.nvm"
    backup = tmp_path / "old-card-backup.nvm"
    shutil.copyfile(original_nvm, backup)
    saved_image = backup.read_bytes()
    cap = slot_root / "build/card-unlimited/releasepass/card/javacard/card.cap"
    cap.parent.mkdir(parents=True)
    root = Path(os.environ["RELEASEPASS_CARD_ROOT"])
    shutil.copyfile(
        Path(
            os.environ.get(
                "RELEASEPASS_TEST_CAP",
                str(root / "build/card-unlimited/releasepass/card/javacard/card.cap"),
            )
        ),
        cap,
    )
    slots = CardSlots(slot_root, n["app"])
    slots.observe(n["call"]("GET", "/session"))
    slots._original = lambda action: None
    n["app"].state.card_slots = slots
    n["app"].state.pool_data_dir = n["runtime"].data_dir.parent / "bridge"
    pool = RuntimePool(slots, n["backend"], TraceBuffer())
    n["app"].state.runtime_pool = pool
    if recover:
        for _ in range(3):
            assert (
                n["bridge"]
                .post("/verify-pin", headers=n["owner_bridge"], json={"pin": "999999"})
                .status_code
                >= 400
            )
        assert n["call"]("GET", "/session")["retries"] == 0
    owner_id = n["backend"].get("/me", headers=n["owner"]).json()["id"]
    job = {
        "old_card_id": old_id,
        "old_slot_id": "original",
        "owner_id": owner_id,
        "username": "approver",
        "recover_source": recover,
    }
    checkpoints = []
    original_request = n["bridge"].request
    seen = []
    dropped = [False]
    owner_tokens = {n["owner"]["Authorization"]}

    def capture(method, path, *args, **kwargs):
        seen.append((method, str(path), kwargs.get("headers", {}).get("Authorization")))
        response = original_request(method, path, *args, **kwargs)
        if (
            lost_reply
            and str(path).endswith("/enrollments/personalize")
            and response.status_code == 200
            and not dropped[0]
        ):
            import httpx

            dropped[0] = True
            return httpx.Response(503, json={"detail": {"code": "BACKEND_UNAVAILABLE"}})
        return response

    monkeypatch.setattr(n["bridge"], "request", capture)

    def operation():
        return CardReplacement(
            n["backend"],
            n["bridge"],
            n["admin"],
            n["owner"],
            job,
            lambda saved: checkpoints.append(copy.deepcopy(saved)),
            lambda purpose: {"source": "123456", "recovery": "654321", "replacement": "789012"}[
                purpose
            ],
        )

    try:
        if lost_reply:
            with pytest.raises(ReplacementError):
                operation().run()
            assert not job.get("done") and job["old_retired"] and "export" in job
            assert original_nvm.is_file()
            pool.close()
            n["owner"] = auth(n["backend"], "approver", "resumed-replacement")
            owner_tokens.add(n["owner"]["Authorization"])
        result = operation().run()
        new = result["new_card_id"]
        assert result["done"] and new != old_id
        assert result["export"]["archive"]["archived"] == 1
        assert backup.read_bytes() == saved_image and original_nvm.is_file()
        assert not any(
            secret in json.dumps(checkpoints) for secret in ("123456", "654321", "789012")
        )
        assert all("quota" not in path for _, path, _ in seen)
        assert all(
            actor in owner_tokens
            for _, path, actor in seen
            if path.endswith(("/pin-reset", "/enrollments/personalize"))
        )
        api = n["backend"]
        assert api.get(f"/cards/{old_id}", headers=n["admin"]).json()["status"] == "REVOKED"
        assert api.get(f"/cards/{old_id}/keys", headers=n["owner"]).json() == old_keys
        assert api.get(f"/cards/{new}/keys", headers=n["owner"]).json() != old_keys
        history = api.get(f"/cards/{old_id}/receipt-archives", headers=n["owner"]).json()
        assert history["total"] == 1
        assert (
            api.get(f"/approvals/{decision['approval']['id']}", headers=n["owner"]).json()[
                "effective"
            ]
            is False
        )
        assert not api.get("/me", headers=n["owner"]).json()["card_activation_required"]
        assert [
            c["id"]
            for c in api.get("/me/cards", headers=n["owner"]).json()
            if c["status"] == "ACTIVE"
        ] == [new]
        count = len(slots.list()["slots"])
        assert operation().run()["new_card_id"] == new
        assert len(slots.list()["slots"]) == count
        pool.close()
        op = operation()
        op.local("POST", "connection/connect", {"card_id": new})
        assert op.local("POST", "bridge/verify-pin", {"pin": "789012"})["verified"]
        assert op.local("GET", "bridge/profile")["profile"] == result["export"]["profile"]
        photo = op.local("GET", "bridge/profile/photo")
        for field in ("has_photo", "mime_type", "image_base64", "sha256"):
            assert photo.get(field) == result["export"]["photo"].get(field)
        assert op.local("GET", "bridge/capabilities")["unlimited_signing"]
        if not recover and not lost_reply:
            from uuid import uuid4

            from sqlalchemy.orm import Session

            from app.models.releases import ReleaseRequest

            with Session(n["engine"]) as db, db.begin():
                previous = db.get_one(ReleaseRequest, n["request_id"])
                fresh = ReleaseRequest(
                    **{
                        field: getattr(previous, field)
                        for field in (
                            "project_id",
                            "artifact_id",
                            "environment_id",
                            "device_id",
                            "requester_id",
                            "approver_id",
                            "reason",
                            "action",
                            "revision",
                            "created_at",
                            "updated_at",
                        )
                    },
                    status="PENDING_APPROVAL",
                )
                db.add(fresh)
                db.flush()
                request_id = fresh.id
            challenge = api.post(
                f"/release-requests/{request_id}/signing-challenges",
                headers=n["owner"] | {"Idempotency-Key": str(uuid4())},
                json=signing_body(api, n["owner"], request_id, new),
            )
            assert challenge.status_code == 200, challenge.text
            signed = op.local(
                "POST",
                "bridge/decisions/sign",
                {"challenge_id": challenge.json()["id"], "pin": "789012"},
            )
            assert signed["backend_accepted"] and signed["approval"]["card_id"] == new
            assert op.local("GET", "bridge/signing-state")["sign_counter"] == "1"
        op.local("POST", "release")
    finally:
        pool.close()
