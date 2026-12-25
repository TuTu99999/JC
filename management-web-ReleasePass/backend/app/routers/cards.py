from hashlib import sha256
from secrets import token_hex
from time import time
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import ColumnElement, func, select
from starlette.responses import JSONResponse

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.card_serials import allocate_card_id
from app.models.cards import Card, CardKey, CardStatus, Enrollment, Profile, Receipt
from app.routers.inventory import Key, body_hash, check_version, json_response
from app.schemas.accounts import Input
from app.schemas.cards import (
    ArchiveInput,
    CardKeyView,
    CardRegistryItem,
    CardView,
    EnrollmentInput,
    EnrollmentProof,
    EnrollmentView,
    KeyPolicy,
    PinPolicy,
    ProfileView,
    ReceiptPage,
    ReceiptView,
    RevocationSync,
    SignedCounter,
)
from app.schemas.releases import Reason
from app.security.card_signatures import (
    card_event_hash,
    signed_counter_message,
    verify_card_signature,
)
from app.security.policy import card_access, require_cardholder, require_enrollment_admin
from app.security.tokens import Authenticated, CardEnroller, Database, ManageCards
from app.services.accounts import audit
from app.services.cards import (
    DAY,
    card_view,
    get_card,
    get_key,
    record_counter,
    require_enrollable,
    require_next_counter,
)

router = APIRouter()


class RevocationInput(Input):
    reason: Reason


def visible_cards(db: Database, identity: Authenticated) -> list[CardView]:
    query = select(Card).where(card_access(identity.user)).order_by(Card.id)
    return [card_view(db, card) for card in db.scalars(query)]


@router.get("/cards")
def list_cards(
    db: Database,
    admin: ManageCards,
    owner_query: Annotated[str | None, Query(max_length=128)] = None,
    status: CardStatus | None = None,
) -> list[CardRegistryItem]:
    display_name = Profile.display_name
    statement = (
        select(Card, CardKey, User.username, display_name)
        .join(CardKey, (CardKey.card_id == Card.id) & (CardKey.key_version == Card.key_version))
        .join(User, User.id == Card.owner_id)
        .outerjoin(Profile, Profile.user_id == User.id)
        .order_by(Card.id)
    )
    if status is not None:
        statement = statement.where(Card.status == status)
    return [
        CardRegistryItem(
            **card_view(db, card, card_key).model_dump(),
            owner_username=username,
            owner_display_name=name or username,
        )
        for card, card_key, username, name in db.execute(statement)
        if not owner_query
        or owner_query.casefold() in username.casefold()
        or owner_query.casefold() in (name or "").casefold()
    ]


@router.get("/me/cards", response_model=list[CardView])
def own_cards(db: Database, identity: Authenticated) -> list[CardView]:
    # Personal discovery does not grant access to the administrative registry,
    # including when an administrator also holds an Approver membership.
    rows = db.scalars(select(Card).where(Card.owner_id == identity.user.id).order_by(Card.id))
    return [card_view(db, card) for card in rows]


@router.get("/cards/key-notices")
def key_notices(db: Database, identity: Authenticated) -> list[CardView]:
    return [card for card in visible_cards(db, identity) if card.key_status != "VALID"]


@router.get("/cards/pin-notices")
def pin_notices(db: Database, identity: Authenticated) -> list[CardView]:
    return [card for card in visible_cards(db, identity) if card.pin_status != "VALID"]


@router.post("/cards/enrollments")
def create_enrollment(
    db: Database,
    admin: CardEnroller,
    request: Request,
    body: EnrollmentInput,
) -> EnrollmentView:
    if not admin.is_admin:
        if body.user_id != admin.id or not admin.card_activation_required:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Only a new account may issue its own card.")
        body = body.model_copy(update={"pin_validity_days": 90, "key_validity_days": 365})
    require_enrollable(db, body.user_id)
    enrollment = Enrollment(
        card_id=allocate_card_id(db.connection()),
        **body.model_dump(),
        admin_id=admin.id,
        nonce=token_hex(32),
        expires_at=int(time()) + 300,
    )
    db.add(enrollment)
    db.flush()
    audit(db, request, admin.id, "card.enrollment_create", "enrollment", enrollment.id)
    db.commit()
    return EnrollmentView.model_validate(enrollment)


@router.post("/cards/enrollments/{enrollment_id}/complete")
def complete_enrollment(
    db: Database,
    admin: ManageCards,
    request: Request,
    enrollment_id: str,
    body: EnrollmentProof,
) -> CardView:
    enrollment = db.get(Enrollment, enrollment_id, with_for_update=True)
    if enrollment is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Enrollment not found.")
    require_enrollment_admin(admin, enrollment)
    now = int(time())
    if enrollment.completed_at is not None or enrollment.expires_at <= now:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Enrollment is no longer open.")
    require_enrollable(db, enrollment.user_id)
    public_key = body.public_key_hex.lower()
    verify_card_signature(public_key, body.proof_signature_hex, bytes.fromhex(enrollment.nonce))
    if db.scalar(select(CardKey.card_id).where(CardKey.public_key_hex == public_key)):
        raise ApiError(409, ErrorCode.INVALID_STATE, "Public key is already registered.")
    card = Card(
        id=enrollment.card_id,
        owner_id=enrollment.user_id,
        status=CardStatus.ACTIVE,
        key_validity_days=enrollment.key_validity_days,
        pin_validity_days=enrollment.pin_validity_days,
        pin_changed_at=now,
        pin_expires_at=now + enrollment.pin_validity_days * DAY,
    )
    db.add(card)
    db.flush()
    db.add(
        CardKey(
            card_id=card.id,
            key_version=1,
            public_key_hex=public_key,
            fingerprint=sha256(bytes.fromhex(public_key)).hexdigest(),
            valid_from=now,
            expires_at=now + enrollment.key_validity_days * DAY,
        )
    )
    enrollment.completed_at = now
    audit(db, request, admin.id, "card.enroll", "card", card.id)
    db.commit()
    return card_view(db, card)


@router.get("/cards/{card_id}")
def card_details(db: Database, identity: Authenticated, card_id: str) -> CardView:
    return card_view(db, get_card(db, identity.user, card_id))


@router.get("/cards/{card_id}/keys")
def card_keys(db: Database, identity: Authenticated, card_id: str) -> list[CardKeyView]:
    get_card(db, identity.user, card_id)
    return [
        CardKeyView.model_validate(key)
        for key in db.scalars(
            select(CardKey).where(CardKey.card_id == card_id).order_by(CardKey.key_version)
        )
    ]


def update_card(
    db: Database,
    admin: ManageCards,
    request: Request,
    card_id: str,
    body: RevocationInput | KeyPolicy | PinPolicy,
) -> CardView:
    card = get_card(db, admin, card_id)
    db.refresh(card, with_for_update=True)
    if card.status != CardStatus.ACTIVE:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card is revoked.")
    if isinstance(body, RevocationInput):
        action = "revoke"
        card.status = CardStatus.REVOKED
        card.revoked_reason = body.reason
        card.revoked_at = int(time())
    elif isinstance(body, KeyPolicy):
        action = "rotation_policy"
        card.key_validity_days = body.key_validity_days
    else:
        action = "pin_policy"
        card.pin_validity_days = body.pin_validity_days
    card.version += 1
    audit(db, request, admin.id, f"card.{action}", "card", card.id, payload=body.model_dump())
    db.commit()
    return card_view(db, card)


@router.post("/cards/{card_id}/revoke")
def revoke_card(
    db: Database,
    admin: ManageCards,
    request: Request,
    card_id: str,
    body: RevocationInput,
) -> CardView:
    return update_card(db, admin, request, card_id, body)


@router.post("/cards/{card_id}/rotation-policy")
def rotation_policy(
    db: Database,
    admin: ManageCards,
    request: Request,
    card_id: str,
    body: KeyPolicy,
) -> CardView:
    return update_card(db, admin, request, card_id, body)


@router.post("/cards/{card_id}/pin-policy")
def pin_policy(
    db: Database,
    admin: ManageCards,
    request: Request,
    card_id: str,
    body: PinPolicy,
) -> CardView:
    return update_card(db, admin, request, card_id, body)


@router.get("/me/profile")
def profile_details(db: Database, identity: Authenticated) -> ProfileView:
    return profile_for_user(db, identity.user)


@router.get("/cards/{card_id}/profile", response_model=ProfileView)
def registered_profile(db: Database, identity: Authenticated, card_id: str) -> ProfileView:
    card = get_card(db, identity.user, card_id)
    return profile_for_user(db, db.get_one(User, card.owner_id), card)


def profile_for_user(db: Database, user: User, card: Card | None = None) -> ProfileView:
    profile = db.get(Profile, user.id)
    card = card or db.scalar(
        select(Card)
        .where(Card.owner_id == user.id)
        .order_by(
            (Card.status == CardStatus.ACTIVE).desc(),
            Card.revoked_at.desc().nulls_last(),
            Card.id,
        )
        .limit(1)
    )
    if profile is None:
        return ProfileView(
            display_name=user.username,
            employee_code=user.id,
            email=None,
            department=None,
            profile_version=1,
            synced_at=None,
            card_id=card.id if card else None,
            card_status=card.status if card else None,
        )
    return ProfileView(
        display_name=profile.display_name,
        employee_code=profile.employee_code,
        email=profile.email,
        department=profile.department,
        profile_version=profile.profile_version,
        synced_at=profile.synced_at,
        card_id=card.id if card else None,
        card_status=card.status if card else None,
        job_title=profile.job_title,
        photo_sha256=profile.photo_sha256,
        photo_content_type=profile.photo_content_type,
    )


def archive_page(
    db: Database,
    owner_id: str | None,
    card_id: str | None,
    offset: int,
    limit: int,
) -> ReceiptPage:
    condition: ColumnElement[bool]
    if card_id is None:
        condition = Receipt.card_id.in_(select(Card.id).where(Card.owner_id == owner_id))
    else:
        condition = Receipt.card_id == card_id
    total = db.scalar(select(func.count()).select_from(Receipt).where(condition)) or 0
    rows = db.scalars(
        select(Receipt)
        .where(condition)
        .order_by(
            Receipt.archived_at.desc(),
            Receipt.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    )
    return ReceiptPage(
        items=[ReceiptView.model_validate(row) for row in rows],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/me/receipt-archives")
def own_receipts(
    db: Database,
    identity: Authenticated,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> ReceiptPage:
    return archive_page(db, identity.user.id, None, offset, limit)


@router.get("/cards/{card_id}/receipt-archives")
def card_receipts(
    db: Database,
    identity: Authenticated,
    card_id: str,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> ReceiptPage:
    get_card(db, identity.user, card_id)
    return archive_page(db, None, card_id, offset, limit)


@router.post("/cards/{card_id}/receipt-archives", response_model=list[ReceiptView])
def save_receipts(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    card_id: str,
    body: ArchiveInput,
) -> Response:
    card = get_card(db, identity.user, card_id, owner_only=True)
    require_cardholder(db, identity.user, card)

    def operation() -> Response:
        db.refresh(identity.user, with_for_update=True)
        db.refresh(card, with_for_update=True)
        require_cardholder(db, identity.user, card)
        rows = []
        created = 0
        for proof in body.receipts:
            signing_key = get_key(db, card.id, proof.key_version)
            digest = proof.descriptor_hash.lower()
            signature = proof.signature_hex.lower()
            verify_card_signature(
                signing_key.public_key_hex,
                signature,
                signed_counter_message(bytes.fromhex(digest), proof.sign_counter),
            )
            row = db.scalar(
                select(Receipt).where(
                    Receipt.card_id == card.id,
                    Receipt.sign_counter == proof.sign_counter,
                )
            )
            if row is None:
                row = Receipt(
                    card_id=card.id,
                    key_version=proof.key_version,
                    descriptor_hash=digest,
                    sign_counter=proof.sign_counter,
                    signature_hex=signature,
                    archived_at=int(time()),
                )
                db.add(row)
                created += 1
            elif (row.key_version, row.descriptor_hash, row.signature_hex) != (
                proof.key_version,
                digest,
                signature,
            ):
                raise ApiError(
                    409, ErrorCode.INVALID_STATE, "Receipt counter has a different proof."
                )
            rows.append(row)
        db.flush()
        audit(
            db,
            request,
            identity.user.id,
            "card.archive_receipts",
            "card",
            card.id,
            payload={"created": created},
        )
        return JSONResponse([ReceiptView.model_validate(row).model_dump() for row in rows])

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/cards/{card_id}/pin-events", response_model=CardView)
def change_pin(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    card_id: str,
    body: SignedCounter,
) -> Response:
    card = get_card(db, identity.user, card_id, owner_only=True)
    require_cardholder(db, identity.user, card)

    def operation() -> Response:
        db.refresh(identity.user, with_for_update=True)
        db.refresh(card, with_for_update=True)
        require_cardholder(db, identity.user, card)
        if card.status != CardStatus.ACTIVE or body.key_version != card.key_version:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card or key is unavailable.")
        signing_key = get_key(db, card.id, card.key_version)
        if signing_key.expires_at <= int(time()):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card key is expired.")
        require_next_counter(card, body.sign_counter)
        digest = card_event_hash("releasepass.card.pin-event.v1", card.id, card.key_version)
        verify_card_signature(
            signing_key.public_key_hex,
            body.signature_hex,
            signed_counter_message(digest, body.sign_counter),
        )
        card.pin_changed_at = int(time())
        card.pin_expires_at = card.pin_changed_at + card.pin_validity_days * DAY
        record_counter(db, card, body.sign_counter, "card.pin_change", request.state.correlation_id)
        card.version += 1
        audit(db, request, identity.user.id, "card.pin_changed", "card", card.id)
        return json_response(card_view(db, card))

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/cards/{card_id}/revocation-sync", response_model=CardView)
def sync_revocation(
    db: Database,
    admin: ManageCards,
    key: Key,
    request: Request,
    card_id: str,
    body: RevocationSync,
) -> Response:
    card = get_card(db, admin, card_id)

    def operation() -> Response:
        db.refresh(card, with_for_update=True)
        check_version(card.version, body.expected_version)
        if card.status != CardStatus.REVOKED or card.revocation_synced_to_card_at is not None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card cannot sync revocation.")
        signing_key = get_key(db, card.id, card.key_version)
        check_version(card.key_version, body.key_version)
        digest = card_event_hash(
            "releasepass.card.revocation-sync.v1",
            card.id,
            card.key_version,
            expected_version=body.expected_version,
        )
        verify_card_signature(signing_key.public_key_hex, body.signature_hex, digest)
        card.revocation_synced_to_card_at = int(time())
        card.version += 1
        audit(db, request, admin.id, "card.sync_revocation", "card", card.id)
        return json_response(card_view(db, card))

    return key.execute(f"user:{admin.id}", body_hash(body), operation)
