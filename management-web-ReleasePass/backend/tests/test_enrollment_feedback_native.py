import json
import os
import shutil
import socket
import subprocess
import threading
import time
from io import BytesIO
from pathlib import Path

import pytest
import uvicorn
from PIL import Image
from test_approvals import approval_setup  # noqa: F401
from test_oracle_native import native_card  # noqa: F401

pytestmark = pytest.mark.skipif(
    not os.environ.get("RELEASEPASS_CARD_ROOT"),
    reason="Set RELEASEPASS_CARD_ROOT for isolated Oracle",
)


@pytest.mark.parametrize("native_card", ["blank"], indirect=True)
@pytest.mark.parametrize("image_format", ["PNG", "JPEG"])
def test_actual_enrollment_click_shows_validation_and_success_near_button(
    native_card,  # noqa: F811
    tmp_path,
    image_format,
):
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            native_card["app"], host="127.0.0.1", port=port, lifespan="off", log_level="warning"
        )
    )
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        # A normal camera-sized input far above the card's record capacity.
        image = tmp_path / ("photo.png" if image_format == "PNG" else "photo.jpg")
        source = Image.frombytes("RGB", (1000, 720), os.urandom(1000 * 720 * 3))
        output = BytesIO()
        source.save(output, format=image_format, quality=95)
        image.write_bytes(output.getvalue())
        assert image.stat().st_size > 32000
        repo = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [
                shutil.which("node"),
                str(repo / "tools/test_enrollment_feedback.cjs"),
                f"http://127.0.0.1:{port}",
                str(image),
                str(tmp_path / "success.png"),
                native_card["request_id"],
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=150,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        report = json.loads(result.stdout)
        assert (
            report["validation_before_send"]
            and report["visible_success"]
            and report["photo_readback"]
        )
        assert report["source_photo_bytes"] > 32000
        assert 0 < report["stored_photo_bytes"] <= 32000
        # The same registered identity survives an actual Oracle restart.
        native_card["runtime"].stop()
        native_card["runtime"].start()
        call = native_card["call"]
        call("POST", "/connect", json={"reader": native_card["transport"].reader_name})
        assert call("POST", "/verify-pin", json={"pin": "123456"})["card_id"] == report["card_id"]
        assert call("GET", "/profile")["profile"]["employee_code"] == "NV-FEEDBACK"
        call("POST", "/disconnect")
    finally:
        server.should_exit = True
        worker.join(timeout=10)
