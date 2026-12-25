"""Bind an existing PIN-gated native card proof to a canonical submission.

The AUTH ticket's nonce is SHA256(domain || canonical descriptor). Its random
challenge ID and login digest prevent cross-session/replay use. A separate
operation kind and submit endpoint prevent ordinary login proofs being used here.
No applet replacement, PIN transfer to backend, or new card key is needed.
"""

from hashlib import sha256
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.card_wire import protocol
from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.cards import Card, CardStatus
from app.models.inventory import Artifact
from app.models.oracle import OracleOperation
from app.models.releases import ReleaseAction, ReleaseRequest, RequestStatus
from app.models.submissions import DeveloperSubmission
from app.schemas.releases import SignedSubmission, SubmissionPrepare
from app.security.card_signatures import canonical_bytes
from app.security.policy import require_request_owner
from app.security.tokens import Identity
from app.services.cards import require_active_card
from app.services.deployment_state import current_deployment
from app.services.oracle_crypto import seal, sign_ticket, verify
from app.services.oracle_state import create_operation, now, operation, owned, state

wire: Any = protocol
DOMAIN = b"releasepass.developer-submission.v1\x00"


def descriptor(db: Session, row: ReleaseRequest, action: str) -> dict[str, Any]:
    artifact = db.get_one(Artifact, row.artifact_id)
    base_id = row.base_deployment_id
    if row.action == ReleaseAction.RELEASE and row.approver_ids is not None:
        current = current_deployment(db, row.device_id)
        base_id = current.id if current else None
    return {
        "domain": "releasepass.developer-submission.v1",
        "submission_action": action,
        "request_id": row.id,
        "revision": row.revision + (1 if action == "resubmit" else 0),
        "project_id": row.project_id,
        "requester_id": row.requester_id,
        "release_id": row.release_id,
        "action": row.action.value,
        "reason": row.reason,
        "approver_ids": sorted(row.approver_ids or ([row.approver_id] if row.approver_id else [])),
        "environment_id": row.environment_id,
        "device_id": row.device_id,
        "base_deployment_id": base_id,
        "target_deployment_id": row.target_deployment_id,
        "artifact_id": artifact.id,
        "artifact_sha256": artifact.sha256,
        "package_name": artifact.package_name,
        "version_code": artifact.version_code,
        "version_name": artifact.version_name,
        "size": artifact.size,
        "certificate_sha256": artifact.certificate_sha256,
        "permissions": sorted(artifact.permissions),
    }


def prepare(
    db: Session,
    settings: Settings,
    identity: Identity,
    release: ReleaseRequest,
    body: SubmissionPrepare,
) -> dict[str, Any]:
    require_request_owner(db, identity.user, release)
    cards = db.scalars(
        select(Card).where(Card.owner_id == identity.user.id, Card.status == CardStatus.ACTIVE)
    ).all()
    if len(cards) != 1:
        raise ApiError(
            409, ErrorCode.DEVELOPER_CARD_REQUIRED, "One active Developer card is required."
        )
    card = owned(db, identity, cards[0].id)
    key = require_active_card(db, card)
    expires = min(now() + 300, key.expires_at, card.pin_expires_at, identity.session.expires_at)
    content = descriptor(db, release, body.action)
    digest = sha256(DOMAIN + canonical_bytes(content)).digest()
    ticket = wire.auth_ticket(
        str(uuid4()), card.id, card.owner_id, expires, digest, identity.session.token_hash
    )
    row = create_operation(
        db,
        settings,
        identity,
        card.id,
        "SUBMISSION",
        ticket,
        expires,
        key_version=card.key_version,
        pin_generation=state(db, card.id).pin_generation,
        descriptor=content,
        descriptor_hash=digest.hex(),
        revision=release.revision,
        authority_signature_hex=sign_ticket(settings, ticket)["signature_hex"],
    )
    db.flush()
    return view(row.id, row.card_id, row.expires_at, content, release.revision)


def view(
    operation_id: str, card_id: str, expires: int, content: dict[str, Any], revision: int
) -> dict[str, Any]:
    return {
        "id": operation_id,
        "request_id": content["request_id"],
        "revision": revision,
        "action": content["submission_action"],
        "card_id": card_id,
        "expires_at": expires,
        "descriptor": content,
    }


def ticket(
    db: Session, settings: Settings, identity: Identity, operation_id: str
) -> dict[str, Any]:
    candidate = db.get(OracleOperation, operation_id)
    if candidate is None or candidate.kind != "SUBMISSION":
        raise ApiError(409, ErrorCode.INVALID_STATE, "Developer confirmation is unavailable.")
    owned(db, identity, candidate.card_id)
    row, data = operation(db, settings, identity, operation_id, "SUBMISSION")
    release = db.get_one(ReleaseRequest, data["descriptor"]["request_id"])
    require_request_owner(db, identity.user, release)
    require_current(db, release, data)
    return {
        **view(row.id, row.card_id, row.expires_at, data["descriptor"], data["revision"]),
        "ticket_hex": data["ticket_hex"],
        "signature_hex": data["authority_signature_hex"],
    }


def require_current(db: Session, release: ReleaseRequest, data: dict[str, Any]) -> None:
    action = data["descriptor"]["submission_action"]
    allowed = (
        (RequestStatus.DRAFT,)
        if action == "submit"
        else (
            RequestStatus.APPROVED,
            RequestStatus.PENDING_APPROVAL,
            RequestStatus.PARTIALLY_APPROVED,
        )
    )
    if (
        release.revision != data["revision"]
        or release.status not in allowed
        or descriptor(db, release, action) != data["descriptor"]
    ):
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Request changed; confirm it again.")


def confirm(
    db: Session,
    settings: Settings,
    identity: Identity,
    release: ReleaseRequest,
    body: SignedSubmission,
    action: str,
) -> None:
    # Consistent card -> operation lock order with other native card flows.
    candidate = db.get(OracleOperation, str(body.confirmation_id))
    if candidate is None or candidate.kind != "SUBMISSION":
        raise ApiError(409, ErrorCode.INVALID_STATE, "Developer confirmation is required.")
    card = owned(db, identity, candidate.card_id)
    row, data = operation(db, settings, identity, candidate.id, "SUBMISSION")
    if (
        data["descriptor"]["request_id"] != release.id
        or data["descriptor"]["submission_action"] != action
        or data["key_version"] != card.key_version
        or data["pin_generation"] != state(db, card.id).pin_generation
    ):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Developer confirmation no longer matches.")
    require_current(db, release, data)
    key = require_active_card(db, card)
    verify(
        key.public_key_hex,
        body.signature_hex,
        wire.AUTH_PROOF_DOMAIN + bytes.fromhex(data["ticket_hex"]),
    )
    row.consumed_at = now()
    db.add(
        DeveloperSubmission(
            operation_id=row.id,
            request_id=release.id,
            revision=data["descriptor"]["revision"],
            developer_id=identity.user.id,
            card_id=card.id,
            key_version=card.key_version,
            descriptor_hash=data["descriptor_hash"],
            confirmed_at=row.consumed_at,
            evidence=seal(
                settings,
                "developer-submission",
                row.id,
                {**data, "signature_hex": body.signature_hex},
            ),
        )
    )
