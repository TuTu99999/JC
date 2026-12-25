"""Local PIN recovery adapter. No host-side card signing, PIN never reaches backend."""

from hashlib import sha256
from typing import Any
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, SecretStr
from tools.oracle_bridge.runtime_pool import request_bridge


class ResetPIN(BaseModel):
    operation_id: UUID
    pin: SecretStr
    restart: bool = False


def install_recovery(app: FastAPI, backend: Any, identity: Any, checked: Any) -> None:
    pending: dict[str, dict[str, Any]] = {}
    app.state.recovery_pending = pending

    @app.get("/card-console/pin-reset-context/{operation_id}", include_in_schema=False)
    def context(request: Request, operation_id: UUID) -> dict[str, Any]:
        headers, _user = identity(request)
        return checked(
            backend.request(
                "GET", f"/oracle/pin-resets/{operation_id}", headers=headers
            )
        )

    @app.post("/card-console/pin-reset", include_in_schema=False)
    def reset(request: Request, body: ResetPIN) -> dict[str, Any]:
        headers, _user = identity(request)
        operation_id = str(body.operation_id)
        login = sha256(headers["Authorization"].encode()).hexdigest()
        value = body.pin.get_secret_value()
        if len(value) != 6 or not value.isascii() or not value.isdigit():
            raise HTTPException(422, detail={"code": "PIN_FORMAT_INVALID"})
        with request_bridge(
            app, request.headers.get("authorization", "")
        ).state.card_lock:
            # Resume only signed public proof after a lost backend response. Never cache PIN.
            if operation_id in pending:
                saved = pending[operation_id]
                # Backend verifies the current authenticated owner for every proof.
                # No PIN is cached; a new login may reconcile a previously signed result.
                result = checked(
                    backend.request(
                        "POST",
                        f"/oracle/pin-resets/{operation_id}/complete",
                        headers=headers,
                        json={"proof_hex": saved["proof"]},
                    )
                )
                del pending[operation_id]
                return result
            replay = checked(
                backend.request(
                    "GET",
                    f"/oracle/pin-resets/{operation_id}/replay-ticket",
                    headers=headers,
                )
            )
            if replay.get("available"):
                if (
                    request_bridge(
                        app, request.headers.get("authorization", "")
                    ).state.bridge.get("login")
                    != login
                    or (
                        request_bridge(
                            app, request.headers.get("authorization", "")
                        ).state.bridge.get("info")
                        or {}
                    ).get("card_id")
                    != replay["card_id"]
                ):
                    raise HTTPException(409, detail={"code": "CARD_OWNER_MISMATCH"})
                from releasepass import protocol as replay_wire

                raw = (
                    request_bridge(app, request.headers.get("authorization", ""))
                    .state.bridge["transport"]
                    .transmit(
                        replay_wire.command(
                            0x78,
                            replay_wire.envelope(
                                bytes.fromhex(replay["ticket_hex"]),
                                bytes.fromhex(replay["signature_hex"]),
                            ),
                            extended=True,
                        )
                    )
                )
                if raw[-2:] != b"\x90\x00" and not body.restart:
                    raise HTTPException(
                        409, detail={"code": "RECOVERY_RESTART_REQUIRED"}
                    )
                if raw[-2:] == b"\x90\x00":
                    return checked(
                        backend.request(
                            "POST",
                            f"/oracle/pin-resets/{operation_id}/complete",
                            headers=headers,
                            json={"proof_hex": raw[:-2].hex()},
                        )
                    )
            context = checked(
                backend.request(
                    "GET", f"/oracle/pin-resets/{operation_id}", headers=headers
                )
            )
            state = request_bridge(
                app, request.headers.get("authorization", "")
            ).state.bridge
            if (
                state.get("login") != login
                or not state.get("info")
                or state["info"]["card_id"] != context["card_id"]
            ):
                raise HTTPException(409, detail={"code": "CARD_OWNER_MISMATCH"})
            from releasepass import protocol as wire

            transport = state["transport"]

            def apdu(ins, data=b""):
                raw = transport.transmit(wire.command(ins, data, extended=True))
                if raw[-2:] != b"\x90\x00":
                    code = (
                        "PIN_REUSED"
                        if raw[-2:] == b"\x6a\x89"
                        else "CARD_RECOVERY_REJECTED"
                    )
                    raise HTTPException(
                        409,
                        detail={
                            "code": code,
                            "instruction": f"{ins:02X}",
                            "status_word": raw[-2:].hex().upper(),
                        },
                    )
                return raw[:-2]

            capabilities = apdu(0x16)
            if len(capabilities) < 12 or capabilities[11] not in (1, 2):
                raise HTTPException(409, detail={"code": "PIN_RECOVERY_UNSUPPORTED"})
            request_bytes = apdu(0x77, value.encode("ascii"))
            ticket = checked(
                backend.request(
                    "POST",
                    f"/oracle/pin-resets/{operation_id}/ticket",
                    headers=headers,
                    json={"request_hex": request_bytes.hex()},
                )
            )
            proof = apdu(
                0x78,
                wire.envelope(
                    bytes.fromhex(ticket["ticket_hex"]),
                    bytes.fromhex(ticket["signature_hex"]),
                )
                + bytes.fromhex(ticket.get("ciphertext_hex", "")),
            )
            if len(pending) >= 64:
                # Signed receipts are small; a bounded queue cannot grow indefinitely.
                pending.pop(next(iter(pending)))
            pending[operation_id] = {"login": login, "proof": proof.hex()}
            result = checked(
                backend.request(
                    "POST",
                    f"/oracle/pin-resets/{operation_id}/complete",
                    headers=headers,
                    json={"proof_hex": proof.hex()},
                )
            )
            del pending[operation_id]
            state["card_session"] = None
            state["verified_until"] = 0
            state["info"]["retries"] = 3
            return result
