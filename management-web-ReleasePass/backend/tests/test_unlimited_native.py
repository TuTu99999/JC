"""Real applet/bridge/backend signing without a grant, using a disposable NVM."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card, sign  # noqa: F401

from app.models.cards import Card
from app.models.quota import QuotaTransaction
from app.models.releases import ReleaseRequest

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Requires native Oracle toolchain"
)


def test_zero_balance_signs_repeatedly_and_survives_restart(native_card):  # noqa: F811
    native = native_card
    call = native["call"]
    assert call("GET", "/capabilities")["unlimited_signing"]
    with Session(native["engine"]) as db:
        assert db.get_one(Card, native["card_id"]).quota_balance == "0"
    for counter in range(1, 35):
        result = sign(native)
        assert result["backend_accepted"]
        assert call("GET", "/signing-state")["sign_counter"] == str(counter)
        with Session(native["engine"]) as db, db.begin():
            assert db.get_one(Card, native["card_id"]).quota_balance == "0"
            assert db.scalar(select(func.count()).select_from(QuotaTransaction)) == 0
            if counter < 34:
                old = db.get_one(ReleaseRequest, native["request_id"])
                fresh = ReleaseRequest(
                    **{
                        name: getattr(old, name)
                        for name in (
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
                native["request_id"] = fresh.id
    # The same signed receipt is accepted idempotently, never a second approval.
    response = native["backend"].post(
        f"/oracle/cards/{native['card_id']}/decision-receipts",
        headers=native["owner"] | {"Idempotency-Key": str(uuid4())},
        json={"receipt_hex": result["receipt"]["receipt_hex"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["sign_counter"] == "34"
    call("POST", "/disconnect")
    native["runtime"].stop()
    native["runtime"].start()
    call("POST", "/connect", json={"reader": native["transport"].reader_name})
    call("POST", "/verify-pin", json={"pin": "123456"})
    assert call("GET", "/signing-state")["sign_counter"] == "34"
    assert call("GET", "/profile")["profile"]["display_name"] == "Pham Khac Tu"
    assert call("GET", "/storage")["receipt_count"] == 2
