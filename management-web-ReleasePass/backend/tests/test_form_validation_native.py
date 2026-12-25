import os

import pytest
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"), reason="Native Oracle opt-in"
)


def test_invalid_profile_is_rejected_before_card_write_and_valid_email_survives_restart(
    native_card,  # noqa: F811
):  # noqa: F811
    n = native_card
    call = n["call"]
    before = call("GET", "/profile")["profile"]
    for body in [
        {"email": "bad"},
        {"email": "a..b@example.test"},
        {"display_name": " "},
        {"email": "a\u200bb@example.test"},
        {"department": "ấ" * 43},
    ]:
        response = n["bridge"].post("/profile", headers=n["owner_bridge"], json=body)
        assert response.status_code == 422, response.text
        assert call("GET", "/profile")["profile"] == before
    call("POST", "/profile", json={"email": "  tu@example.test  "})
    expected = before | {"email": "tu@example.test"}
    assert call("GET", "/profile")["profile"] == expected
    call("POST", "/disconnect")
    n["runtime"].stop()
    n["runtime"].start()
    call("POST", "/connect", json={"reader": n["transport"].reader_name})
    call("POST", "/verify-pin", json={"pin": "123456"})
    assert call("GET", "/profile")["profile"] == expected
