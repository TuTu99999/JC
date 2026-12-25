from collections.abc import Collection
from hashlib import sha256
from hmac import digest as hmac_digest
from time import time
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.models.approvals import Challenge, Decision
from app.models.cards import Card, CardStatus
from app.models.quota import (
    GrantStatus,
    QuotaControl,
    QuotaGrant,
    QuotaTransaction,
    TransactionStatus,
    TransactionType,
)
from app.models.releases import ReleaseRequest
from app.schemas.quota import (
    UINT64_MAX,
    BalanceReceipt,
    GrantReceipt,
    GrantTicket,
    GrantView,
    QuotaView,
    TicketView,
)
from app.security.card_signatures import canonical_bytes, verify_card_signature
from app.services.cards import get_key, record_counter, require_active_card

P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
CLAIMING = (GrantStatus.CLAIMING, GrantStatus.PENDING_RECONCILIATION)


def quota_key(settings: Settings) -> ec.EllipticCurvePrivateKey:
    material = hmac_digest(
        settings.audit_key_bytes, b"releasepass.quota.ticket-signing.v1", "sha256"
    )
    return ec.derive_private_key(
        int.from_bytes(material, "big") % (P256_ORDER - 1) + 1, ec.SECP256R1()
    )


def grant_status(grant: QuotaGrant) -> GrantStatus:
    now = int(time())
    if grant.status == GrantStatus.PENDING_ACCEPTANCE and grant.claim_expires_at <= now:
        return GrantStatus.EXPIRED
    if grant.status == GrantStatus.CLAIMING and grant.ticket and grant.ticket["expires_at"] <= now:
        return GrantStatus.PENDING_RECONCILIATION
    return grant.status


def grant_view(grant: QuotaGrant) -> GrantView:
    result = GrantView.model_validate(grant)
    result.status = grant_status(grant)
    return result


def assert_grant_open(grant: QuotaGrant) -> None:
    status = grant_status(grant)
    if status == GrantStatus.CANCELLED:
        raise ApiError(409, ErrorCode.GRANT_CANCELLED, "Grant was cancelled.")
    if status == GrantStatus.EXPIRED:
        raise ApiError(409, ErrorCode.GRANT_EXPIRED, "Grant has expired.")
    if status == GrantStatus.ACCEPTED:
        raise ApiError(409, ErrorCode.GRANT_ALREADY_ACCEPTED, "Grant was already accepted.")


def pending_count(db: Session, card_id: str, *, except_grant: str | None = None) -> int:
    count = (
        select(func.count())
        .select_from(QuotaGrant)
        .where(
            QuotaGrant.card_id == card_id,
            QuotaGrant.status.in_(CLAIMING),
        )
    )
    if except_grant is not None:
        count = count.where(QuotaGrant.id != except_grant)
    return db.scalar(count) or 0


def reconciliation_required(db: Session) -> bool:
    return bool(
        db.scalar(
            select(QuotaControl.reconciliation_required)
            .where(QuotaControl.id == 1)
            .with_for_update(read=True)
        )
    )


def require_reconciled(db: Session, *, card_ids: Collection[str] = ()) -> None:
    if reconciliation_required(db):
        raise ApiError(
            409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Restore reconciliation required."
        )
    if any(pending_count(db, card_id) for card_id in card_ids):
        raise ApiError(409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Quota must be reconciled.")


def require_operational(db: Session, card: Card, *, except_grant: str | None = None) -> None:
    require_reconciled(db)
    if pending_count(db, card.id, except_grant=except_grant):
        raise ApiError(409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Quota must be reconciled.")


def require_quota(db: Session, card: Card) -> None:
    require_operational(db, card)
    if int(card.quota_balance) < 1:
        raise ApiError(409, ErrorCode.QUOTA_INSUFFICIENT, "Card has no signing quota.")


def quota_view(db: Session, card: Card) -> QuotaView:
    pending = pending_count(db, card.id)
    return QuotaView(
        card_id=card.id,
        balance=card.quota_balance,
        as_of=card.quota_as_of or card.pin_changed_at,
        pending_transactions=pending,
        sync_status="PENDING_RECONCILIATION"
        if pending or reconciliation_required(db)
        else "SYNCED",
    )


def receipt_data(
    domain: str,
    card_id: str,
    descriptor_hash: str,
    body: BalanceReceipt,
) -> bytes:
    return canonical_bytes(
        {
            "domain": domain,
            "card_id": card_id,
            "descriptor_hash": descriptor_hash,
            "operation_id": body.operation_id,
            "key_version": body.key_version,
            "sign_counter": body.sign_counter,
            "balance_before": body.balance_before,
            "balance_after": body.balance_after,
        }
    )


def ticket_view(settings: Settings, grant: QuotaGrant) -> TicketView:
    ticket = GrantTicket.model_validate(grant.ticket)
    signing_key = quota_key(settings)
    return TicketView(
        ticket=ticket,
        ticket_hash=sha256(canonical_bytes(ticket.model_dump(mode="json"))).hexdigest(),
        ticket_signature_hex=grant.ticket_signature_hex or "",
        ticket_public_key_hex=signing_key.public_key()
        .public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        .hex(),
    )


def issue_ticket(db: Session, settings: Settings, grant: QuotaGrant, card: Card) -> TicketView:
    from secrets import token_hex

    assert_grant_open(grant)
    state = grant_status(grant)
    if state in CLAIMING:
        if state == GrantStatus.PENDING_RECONCILIATION:
            grant.status = state
        return ticket_view(settings, grant)
    require_operational(db, card)
    active_key = require_active_card(db, card)
    if int(card.quota_balance) + int(grant.amount) > UINT64_MAX:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Grant would exceed maximum quota.")
    now = int(time())
    ticket = GrantTicket(
        domain="releasepass.quota.grant-ticket.v1",
        grant_id=grant.id,
        operation_id=str(uuid4()),
        card_id=card.id,
        owner_id=card.owner_id,
        key_version=active_key.key_version,
        amount=grant.amount,
        balance_before=card.quota_balance,
        counter_before=card.last_sign_counter,
        nonce=token_hex(32),
        issued_at=now,
        expires_at=min(grant.claim_expires_at, now + 300),
    )
    payload = ticket.model_dump(mode="json")
    digest = sha256(canonical_bytes(payload)).digest()
    grant.operation_id = ticket.operation_id
    grant.ticket = payload
    grant.ticket_signature_hex = quota_key(settings).sign(digest, ec.ECDSA(hashes.SHA256())).hex()
    grant.status = GrantStatus.CLAIMING
    grant.version += 1
    return ticket_view(settings, grant)


def accept_ticket(
    db: Session,
    settings: Settings,
    grant: QuotaGrant,
    card: Card,
    body: GrantReceipt,
) -> QuotaTransaction:
    assert_grant_open(grant)
    if grant.status not in CLAIMING or grant.operation_id != body.operation_id:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Grant ticket does not match this operation.")
    envelope = ticket_view(settings, grant)
    ticket = envelope.ticket
    if (
        body.card_id != card.id
        or body.key_version != ticket.key_version
        or body.balance_before != ticket.balance_before
        or body.balance_before != card.quota_balance
        or int(body.balance_after) != int(body.balance_before) + int(grant.amount)
        or int(body.sign_counter) <= int(ticket.counter_before)
    ):
        raise ApiError(
            409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Grant receipt is inconsistent."
        )
    key = get_key(db, card.id, body.key_version)
    verify_card_signature(
        key.public_key_hex,
        body.signature_hex,
        receipt_data("releasepass.quota.grant-receipt.v1", card.id, envelope.ticket_hash, body),
    )
    now = int(time())
    grant.status = GrantStatus.ACCEPTED
    grant.accepted_at = now
    grant.version += 1
    card.quota_balance = body.balance_after
    card.quota_as_of = now
    record_counter(db, card, body.sign_counter, "quota.grant", body.operation_id, allow_older=True)
    card.version += 1
    row = QuotaTransaction(
        type=TransactionType.GRANT_RECEIVED,
        card_id=card.id,
        owner_id=card.owner_id,
        granted_by=grant.granted_by,
        delta=grant.amount,
        balance_before=body.balance_before,
        balance_after=body.balance_after,
        grant_id=grant.id,
        operation_id=body.operation_id,
        key_version=body.key_version,
        sign_counter=body.sign_counter,
        created_at=now,
        status=TransactionStatus.RECONCILED,
        descriptor_hash=envelope.ticket_hash,
        signature_hex=body.signature_hex.lower(),
    )
    db.add(row)
    db.flush()
    return row


def apply_spend(
    db: Session,
    card: Card,
    challenge: Challenge,
    release: ReleaseRequest,
    body: BalanceReceipt,
    *,
    reconciliation: bool = False,
) -> QuotaTransaction:
    if challenge.action == Decision.REVOKE_APPROVAL:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Revocation does not spend quota.")
    if not reconciliation:
        require_quota(db, card)
    elif pending_count(db, card.id):
        raise ApiError(
            409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Reconcile pending grant first."
        )
    if (
        body.operation_id != challenge.id
        or int(body.sign_counter) <= int(challenge.counter_at_creation)
        or body.key_version != challenge.key_version
        or body.balance_before != card.quota_balance
        or int(body.balance_after) != int(body.balance_before) - 1
    ):
        raise ApiError(
            409, ErrorCode.QUOTA_RECONCILIATION_REQUIRED, "Spend receipt is inconsistent."
        )
    key = get_key(db, card.id, body.key_version)
    verify_card_signature(
        key.public_key_hex,
        body.signature_hex,
        receipt_data(
            "releasepass.quota.spend-receipt.v1", card.id, challenge.descriptor_hash, body
        ),
    )
    now = int(time())
    card.quota_balance = body.balance_after
    card.quota_as_of = now
    record_counter(
        db, card, body.sign_counter, "quota.spend", body.operation_id, allow_older=reconciliation
    )
    row = QuotaTransaction(
        type=TransactionType.APPROVAL_SPENT,
        card_id=card.id,
        owner_id=card.owner_id,
        project_id=release.project_id,
        request_id=release.id,
        revision=challenge.revision,
        decision=challenge.action.value,
        delta="-1",
        balance_before=body.balance_before,
        balance_after=body.balance_after,
        operation_id=body.operation_id,
        key_version=body.key_version,
        sign_counter=body.sign_counter,
        created_at=now,
        status=TransactionStatus.RECONCILED,
        descriptor_hash=challenge.descriptor_hash,
        signature_hex=body.signature_hex.lower(),
    )
    db.add(row)
    db.flush()
    return row


def own_quota_card(db: Session, owner_id: str) -> Card:
    row = db.scalar(
        select(Card).where(
            Card.owner_id == owner_id,
            Card.status == CardStatus.ACTIVE,
        )
    )
    if row is None:
        raise ApiError(409, ErrorCode.CARD_UPGRADE_REQUIRED, "No active quota-capable card.")
    return row
