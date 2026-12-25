import json
from hashlib import sha256
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from app.errors import ApiError, ErrorCode


def verify_card_signature(public_key_hex: str, signature_hex: str, message: bytes) -> None:
    try:
        key = ec.EllipticCurvePublicKey.from_encoded_point(
            ec.SECP256R1(), bytes.fromhex(public_key_hex)
        )
        key.verify(bytes.fromhex(signature_hex), message, ec.ECDSA(hashes.SHA256()))
    except (ValueError, InvalidSignature) as exc:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card signature is invalid.") from exc


def canonical_bytes(data: dict[str, Any]) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def card_event_hash(domain: str, card_id: str, key_version: int, **fields: Any) -> bytes:
    return sha256(
        canonical_bytes(
            {
                "domain": domain,
                "card_id": card_id,
                "key_version": key_version,
                **fields,
            }
        )
    ).digest()


def signed_counter_message(digest: bytes, counter: str) -> bytes:
    return digest + int(counter).to_bytes(8, "big")
