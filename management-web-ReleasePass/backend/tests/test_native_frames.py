from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.oracle_bridge.frames import install_frames


def test_frames_are_public_documents_with_restricted_embedding_and_no_credential_bootstrap():
    app = FastAPI()
    install_frames(app)
    with TestClient(app) as client:
        response = client.get(f"/frame/sign?op={uuid4()}")
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        policy = response.headers["Content-Security-Policy"]
        assert "frame-ancestors http://127.0.0.1:5173 http://localhost:5173" in policy
        assert "form-action 'none'" in policy
        assert "unsafe-inline" not in policy
        assert "X-Bridge-Token" not in response.text
        assert 'id="reader"' not in response.text
        assert 'id="connect"' not in response.text
        assert 'id="cancel"' not in response.text
        assert client.get(f"/frame/unsupported?op={uuid4()}").status_code == 404
        assert client.get("/frame/sign?op=not-an-id").status_code == 422
        for flow in ("connect", "change-pin"):
            assert client.get(f"/frame/{flow}?op=RP-2026A-0001").status_code == 200
            assert client.get(f"/frame/{flow}?op=RP-2026A-0000").status_code == 422
        assert client.get("/frame/sign?op=RP-2026A-0001").status_code == 422
        assert client.get("/frame-assets/private.env").status_code == 404
        assert client.get("/frame-assets/frame.js").status_code == 200
        font = client.get("/frame-assets/fonts/be-vietnam-pro-vietnamese-400-normal.woff2")
        assert font.status_code == 200 and font.headers["content-type"] == "font/woff2"
        assert "font-src 'self'" in font.headers["content-security-policy"]
        assert client.get("/frame-assets/fonts/../frames.py").status_code == 404
        assert client.get("/frame-assets/fonts/LICENSE").status_code == 404
        assert '/frame-assets/pin-input.js' in response.text
        assert '/frame-assets/pin-input.css' in response.text
        for asset, media_type in (
            ("pin-input.js", "text/javascript"), ("pin-input.css", "text/css")
        ):
            rendered = client.get("/frame-assets/" + asset)
            assert rendered.status_code == 200
            assert rendered.headers["content-type"].startswith(media_type)
            assert rendered.headers["cache-control"] == "no-store"
        assert 'maxlength="12"' not in response.text
        assert 'maxlength="6"' in response.text
        status = client.get(f"/frame/status?op={uuid4()}")
        assert status.status_code == 200
        assert "status.js" in status.text
        script = client.get("/frame-assets/status.js")
        assert script.status_code == 200
        assert "/card-console/status" in script.text
        assert "/disconnect" not in script.text
        assert "/release" not in script.text
        session = client.get(f"/frame/session?op={uuid4()}")
        assert session.status_code == 200
        assert "session.js" in session.text
        operation_script = client.get("/frame-assets/frame.js").text
        assert "fetch('/card-console/release'" not in operation_script
        assert "compactPin" in operation_script
        assert "ORACLE_READER_NOT_FOUND" in operation_script
        assert "ORACLE_READER_AMBIGUOUS" in operation_script
        assert "reader:readerName" in operation_script
    with TestClient(app, base_url="http://untrusted.invalid") as remote:
        assert remote.get(f"/frame/sign?op={uuid4()}").status_code == 404
