import threading
from hashlib import sha256

from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from tools.oracle_bridge.status import install_status


def test_status_observes_reader_without_connecting_or_disclosing_card_identity():
    app = FastAPI()
    app.state.card_lock = threading.Lock()

    class Transport:
        names = ["JCIDE reader", "Oracle Java Card PCSC Reader 0"]
        reader = None

        def readers(self):
            return self.names

        def connect(self, *_):
            raise AssertionError("A status probe must never connect")

        def transmit(self, *_):
            raise AssertionError("A status probe must never send APDUs")

    transport = Transport()
    app.state.bridge = {"transport": transport, "login": None, "info": {"card_id": "private"}}

    def identity(request: Request):
        if request.headers.get("authorization") != "Bearer owner":
            raise HTTPException(401)

    install_status(app, identity)
    with TestClient(app) as client:
        assert client.get("/card-console/status").status_code == 401
        headers = {"Authorization": "Bearer owner"}
        assert client.get("/card-console/status", headers=headers).json()["reader"] == "available"
        transport.reader = transport.names[1]
        app.state.bridge["login"] = sha256(b"Bearer owner").hexdigest()
        result = client.get("/card-console/status", headers=headers).json()
        assert result["reader"] == "connected"
        assert "private" not in str(result)
        app.state.bridge["login"] = "another session"
        assert client.get("/card-console/status", headers=headers).json()["reader"] == "busy"
        transport.names = ["JCIDE reader"]
        assert client.get("/card-console/status", headers=headers).json()["reader"] == "missing"
        app.state.card_lock.acquire()
        try:
            assert client.get("/card-console/status", headers=headers).json()["reader"] == "busy"
        finally:
            app.state.card_lock.release()
