"""PIN retry unlock adapter. It accepts no PIN and never unwraps a data key."""

from hashlib import sha256
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from tools.oracle_bridge.runtime_pool import request_bridge


class UnlockPIN(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID


def install_unlock(app: FastAPI, backend: Any, identity: Any, checked: Any) -> None:
    @app.get("/card-console/pin-unlock-context/{operation_id}", include_in_schema=False)
    def context(request: Request, operation_id: UUID) -> dict[str, Any]:
        headers, _user = identity(request)
        return checked(backend.request(
            "GET", f"/oracle/pin-unlocks/{operation_id}", headers=headers
        ))

    @app.post("/card-console/pin-unlock", include_in_schema=False)
    def unlock(request: Request, body: UnlockPIN) -> dict[str, Any]:
        headers, _user = identity(request)
        op = str(body.operation_id)
        bridge = request_bridge(app, request.headers.get("authorization", ""))
        with bridge.state.card_lock:
            context = checked(backend.request("GET", f"/oracle/pin-unlocks/{op}", headers=headers))
            state = bridge.state.bridge
            if (state.get("login") != sha256(headers["Authorization"].encode()).hexdigest()
                    or (state.get("info") or {}).get("card_id") != context["card_id"]):
                raise HTTPException(409, detail={"code": "CARD_OWNER_MISMATCH"})
            from releasepass import protocol as wire

            transport = state["transport"]

            def apdu(ins: int, data: bytes = b"") -> bytes:
                raw = transport.transmit(wire.command(ins, data, extended=True))
                if raw[-2:] != b"\x90\x00":
                    raise HTTPException(409, detail={
                        "code": "CARD_UNLOCK_UNSUPPORTED" if raw[-2:] == b"\x6d\x00"
                        else "CARD_UNLOCK_REJECTED",
                        "status_word": raw[-2:].hex().upper(),
                    })
                return raw[:-2]

            capabilities = apdu(0x16)
            if len(capabilities) < 15 or capabilities[14] != 1:
                raise HTTPException(409, detail={"code": "CARD_UNLOCK_UNSUPPORTED"})
            replay = checked(backend.request(
                "GET", f"/oracle/pin-unlocks/{op}/replay-ticket", headers=headers
            ))
            proof = None
            if replay.get("available"):
                packet = wire.envelope(bytes.fromhex(replay["ticket_hex"]),
                                       bytes.fromhex(replay["signature_hex"]))
                raw = transport.transmit(wire.command(0x7C, packet, extended=True))
                if raw[-2:] == b"\x90\x00":
                    proof = raw[:-2]
            if proof is None:
                signed_request = apdu(0x7B)
                ticket = checked(backend.request(
                    "POST", f"/oracle/pin-unlocks/{op}/ticket", headers=headers,
                    json={"request_hex": signed_request.hex()},
                ))
                proof = apdu(0x7C, wire.envelope(bytes.fromhex(ticket["ticket_hex"]),
                                               bytes.fromhex(ticket["signature_hex"])))
            result = checked(backend.request(
                "POST", f"/oracle/pin-unlocks/{op}/complete", headers=headers,
                json={"proof_hex": proof.hex()},
            ))
            info = wire.decode_info(apdu(0x10))
            state["info"] = info
            state["card_session"] = None
            state["verified_until"] = 0
            return result | {"pin_retries_remaining": info["retries"],
                             "unlocked": info["retries"] > 0}
