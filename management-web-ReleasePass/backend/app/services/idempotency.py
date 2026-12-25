import json
import re
from base64 import b64decode, b64encode
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.config import Settings
from app.db import get_session
from app.errors import ApiError, ErrorCode
from app.models.foundation import IdempotencyRecord
from app.security.crypto import decrypt, encrypt


@dataclass(frozen=True)
class Idempotency:
    session: Session
    settings: Settings
    request: Request
    key: str
    raw_body_hash: bytes | None = None

    def execute(
        self,
        actor: str,
        body_hash: bytes,
        operation: Callable[[], Response],
    ) -> Response:
        """Run a finite response mutation. The callback must use this session and never commit."""
        route = f"{self.request.method} {self.request.scope['route'].path}"
        identity = (actor, route, self.key)
        context = json.dumps(("releasepass.idempotency.v1", *identity)).encode()
        lock_id = int.from_bytes(sha256(context).digest()[:8], "big", signed=True)
        request_hash = sha256(
            json.dumps(
                (
                    self.request.url.path,
                    self.request.url.query,
                    self.request.headers.get("Content-Type"),
                    (self.raw_body_hash or body_hash).hex(),
                )
            ).encode()
        ).digest()
        try:
            record = self.session.get(IdempotencyRecord, identity)
            if record is None:
                locked = self.session.scalar(
                    text("SELECT pg_try_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id}
                )
                if not locked:
                    raise ApiError(
                        409, ErrorCode.IDEMPOTENCY_IN_PROGRESS, "Request is in progress."
                    )
                record = self.session.get(IdempotencyRecord, identity)
            if record is not None:
                if record.request_hash != request_hash:
                    raise ApiError(
                        409,
                        ErrorCode.IDEMPOTENCY_KEY_CONFLICT,
                        "Key has already been used with a different request.",
                    )
                response = self._replay(record, context)
                self.session.rollback()
                return response

            response = operation()
            if not 200 <= response.status_code < 300:
                self.session.rollback()
                return response
            snapshot = json.dumps(
                {
                    "body": b64encode(response.body).decode(),
                    "headers": [
                        [name.decode("latin-1"), value.decode("latin-1")]
                        for name, value in response.raw_headers
                        if name.lower() != b"x-correlation-id"
                    ],
                }
            ).encode()
            self.session.add(
                IdempotencyRecord(
                    actor=actor,
                    route=route,
                    key=self.key,
                    request_hash=request_hash,
                    status=response.status_code,
                    encrypted_response=encrypt(
                        self.settings.audit_key_bytes,
                        snapshot,
                        context + response.status_code.to_bytes(2, "big"),
                    ),
                )
            )
            self.session.commit()
            return response
        except BaseException:
            self.session.rollback()
            raise

    def _replay(self, record: IdempotencyRecord, context: bytes) -> Response:
        snapshot = json.loads(
            decrypt(
                self.settings.audit_key_bytes,
                record.encrypted_response,
                context + record.status.to_bytes(2, "big"),
            )
        )
        response = Response(b64decode(snapshot["body"]), status_code=record.status)
        response.raw_headers = [
            (name.encode("latin-1"), value.encode("latin-1")) for name, value in snapshot["headers"]
        ]
        return response


def validate_key(request: Request, key: str | None) -> str:
    values = request.headers.getlist("Idempotency-Key")
    if key is None or len(values) != 1 or re.fullmatch(r"[!-~]{8,128}", key) is None:
        raise ApiError(
            400,
            ErrorCode.IDEMPOTENCY_KEY_REQUIRED,
            "Supply one Idempotency-Key of 8 to 128 visible ASCII characters.",
        )
    return key


async def require_idempotency(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Idempotency:
    validated = validate_key(request, key)
    return Idempotency(
        session=session,
        settings=request.app.state.settings,
        request=request,
        key=validated,
        raw_body_hash=sha256(await request.body()).digest(),
    )


def require_stream_idempotency(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> Idempotency:
    validated = validate_key(request, key)
    return Idempotency(session, request.app.state.settings, request, validated)
