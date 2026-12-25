from base64 import b64decode
from binascii import Error as Base64Error
from hashlib import sha256
from secrets import token_hex
from time import time

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Request, Response
from pydantic import ValidationError
from sqlalchemy import select

from app.errors import ApiError, ErrorCode
from app.models.accounts import User
from app.models.cards import Card, Profile, ProfileChange, ProfileChangeStatus
from app.routers.inventory import Key, body_hash, json_response
from app.routers.profile import (
    MAX_PHOTO_BYTES,
    apply_profile_fields,
    normalize_photo,
    photo_context,
    photo_error,
    writable_profile,
)
from app.schemas.cards import SignedCounter
from app.schemas.profile import (
    PhotoType,
    ProfileChangeContent,
    ProfileChangeDescriptor,
    ProfileChangeInput,
    ProfileChangeView,
    ProfileFields,
    ProfilePhotoDigest,
    ProfilePhotoInput,
)
from app.security.card_signatures import (
    canonical_bytes,
    signed_counter_message,
    verify_card_signature,
)
from app.security.crypto import decrypt, encrypt
from app.security.policy import Action, hidden_resource, require_system_capability
from app.security.tokens import Authenticated, Database, auth_invalid
from app.services.accounts import audit
from app.services.cards import get_card, record_counter, require_active_card

router = APIRouter()
PROFILE_CHANGE_TTL = 600


def invalid_change() -> ApiError:
    return ApiError(409, ErrorCode.PROFILE_CHANGE_INVALID, "Profile change is invalid or closed.")


def prepare_photo(photo: ProfilePhotoInput) -> tuple[bytes, PhotoType]:
    if len(photo.data_base64) > 4 * ((MAX_PHOTO_BYTES + 2) // 3):
        raise photo_error(413, ErrorCode.PHOTO_TOO_LARGE, "Photo exceeds 32 KiB.")
    try:
        raw = b64decode(photo.data_base64, validate=True)
    except (Base64Error, ValueError) as exc:
        raise photo_error(422, ErrorCode.VALIDATION_ERROR, "Invalid base64 photo.") from exc
    if len(raw) > MAX_PHOTO_BYTES:
        raise photo_error(413, ErrorCode.PHOTO_TOO_LARGE, "Photo exceeds 32 KiB.")
    return normalize_photo(raw, photo.content_type)


def change_content(change: ProfileChange) -> ProfileChangeContent:
    return ProfileChangeContent(
        fields=ProfileFields.model_validate(change.fields) if change.fields is not None else None,
        photo=ProfilePhotoDigest(content_type=change.photo_content_type, sha256=change.photo_sha256)
        if change.photo_content_type is not None and change.photo_sha256 is not None
        else None,
    )


def content_hash(content: ProfileChangeContent) -> str:
    return sha256(canonical_bytes(content.model_dump())).hexdigest()


def change_descriptor(change: ProfileChange, card: Card) -> ProfileChangeDescriptor:
    return ProfileChangeDescriptor(
        card_id=card.id,
        key_version=change.key_version,
        content_hash=change.content_hash,
        nonce=change.nonce,
        expires_at=change.expires_at,
        owner_user_id=card.owner_id,
    )


def change_view(change: ProfileChange, card: Card) -> ProfileChangeView:
    descriptor = change_descriptor(change, card)
    content = change_content(change)
    status = change.status
    if status == ProfileChangeStatus.PENDING and change.expires_at <= int(time()):
        status = ProfileChangeStatus.EXPIRED
    return ProfileChangeView(
        id=change.id,
        card_id=card.id,
        created_by=change.created_by,
        content_hash=change.content_hash,
        status=status,
        expires_at=change.expires_at,
        completed_at=change.completed_at,
        descriptor=descriptor,
        descriptor_hash=sha256(canonical_bytes(descriptor.model_dump())).hexdigest(),
        fields=content.fields,
        photo=content.photo,
    )


def get_change(db: Database, user: User, change_id: str) -> ProfileChange:
    change = db.get(ProfileChange, change_id)
    if change is None:
        raise hidden_resource(user, "Profile change not found.")
    return change


@router.post("/cards/{card_id}/profile-changes", response_model=ProfileChangeView)
def create_profile_change(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    card_id: str,
    body: ProfileChangeInput,
) -> Response:
    actor = identity.user
    # Owners may stage their own edits. Existing administrative requests remain
    # compatible; applying either kind still requires the owner's card signature.
    card = get_card(db, actor, card_id)

    def operation() -> Response:
        owner = db.get_one(User, card.owner_id, with_for_update=True, populate_existing=True)
        db.refresh(card, with_for_update=True)
        card_key = require_active_card(db, card)
        if not owner.active:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card owner is disabled.")
        profile = db.get(Profile, owner.id)
        change = ProfileChange(
            card_id=card.id,
            created_by=actor.id,
            key_version=card_key.key_version,
            profile_version=profile.profile_version if profile is not None else 1,
            fields=body.fields.model_dump() if body.fields is not None else None,
            nonce=token_hex(32),
            status=ProfileChangeStatus.PENDING,
        )
        if body.photo is not None:
            photo, change.photo_content_type = prepare_photo(body.photo)
            change.photo = encrypt(key.settings.audit_key_bytes, photo, photo_context(owner.id))
            change.photo_sha256 = sha256(photo).hexdigest()
        change.content_hash = content_hash(change_content(change))
        change.expires_at = int(time()) + PROFILE_CHANGE_TTL
        db.add(change)
        db.flush()
        audit(
            db,
            request,
            actor.id,
            "profile_change.create",
            "profile_change",
            change.id,
            payload={"card_id": card.id, "content_hash": change.content_hash},
        )
        return json_response(change_view(change, card))

    return key.execute(f"user:{actor.id}", body_hash(body), operation)


@router.get("/profile-changes/{change_id}")
def read_profile_change(db: Database, identity: Authenticated, change_id: str) -> ProfileChangeView:
    user = identity.user
    change = get_change(db, user, change_id)
    card = db.get_one(Card, change.card_id)
    if user.id != card.owner_id:
        if user.id != change.created_by:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Profile change access required.")
        require_system_capability(user, Action.ADMIN_CARDS)
    return change_view(change, card)


@router.get("/cards/{card_id}/profile-changes", response_model=list[ProfileChangeView])
def list_profile_changes(
    db: Database, identity: Authenticated, card_id: str
) -> list[ProfileChangeView]:
    card = get_card(db, identity.user, card_id)
    changes = db.scalars(
        select(ProfileChange)
        .where(
            ProfileChange.card_id == card.id,
            ProfileChange.status == ProfileChangeStatus.PENDING,
            ProfileChange.expires_at > int(time()),
        )
        .order_by(ProfileChange.expires_at, ProfileChange.id)
    ).all()
    return [change_view(change, card) for change in changes]


@router.post("/profile-changes/{change_id}/complete", response_model=ProfileChangeView)
def complete_profile_change(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    change_id: str,
    body: SignedCounter,
) -> Response:
    user = identity.user
    change = get_change(db, user, change_id)
    card = get_card(db, user, change.card_id, owner_only=True)

    def operation() -> Response:
        db.refresh(user, with_for_update=True)
        session = identity.session
        db.refresh(session, with_for_update=True)
        db.refresh(card, with_for_update=True)
        db.refresh(change, with_for_update=True)
        now = int(time())
        if not user.active or session.revoked_at is not None or session.expires_at <= now:
            raise auth_invalid()
        if (
            change.status != ProfileChangeStatus.PENDING
            or change.expires_at <= now
            or change.key_version != body.key_version
            or change.key_version != card.key_version
        ):
            raise invalid_change()

        try:
            card_key = require_active_card(db, card)
            descriptor = change_descriptor(change, card)
            digest = sha256(canonical_bytes(descriptor.model_dump())).digest()
            verify_card_signature(
                card_key.public_key_hex,
                body.signature_hex,
                signed_counter_message(digest, body.sign_counter),
            )
            content = change_content(change)
            if content_hash(content) != change.content_hash:
                raise invalid_change()
            if content.photo is not None and change.photo is not None:
                photo = decrypt(key.settings.audit_key_bytes, change.photo, photo_context(user.id))
                if sha256(photo).hexdigest() != content.photo.sha256:
                    raise invalid_change()
            elif change.photo is not None or content.photo is not None:
                raise invalid_change()
            profile = writable_profile(db, user, change.profile_version)
            record_counter(db, card, body.sign_counter, "profile_change", change.id)
        except (ApiError, InvalidTag, ValidationError) as exc:
            if isinstance(exc, ApiError) and exc.body.code in (
                ErrorCode.AUTH_INVALID,
                ErrorCode.PROFILE_CHANGE_INVALID,
            ):
                raise
            raise invalid_change() from exc

        if content.fields is not None:
            apply_profile_fields(profile, content.fields)
        if content.photo is not None:
            profile.photo = change.photo
            profile.photo_content_type = content.photo.content_type
            profile.photo_sha256 = content.photo.sha256
        profile.profile_version += 1
        profile.synced_at = now
        card.version += 1
        change.status = ProfileChangeStatus.COMPLETED
        change.completed_at = now
        change.completed_session_id = session.id
        audit(
            db,
            request,
            user.id,
            "profile_change.complete",
            "profile_change",
            change.id,
            payload={
                "card_id": card.id,
                "content_hash": change.content_hash,
                "sign_counter": body.sign_counter,
            },
        )
        return json_response(change_view(change, card))

    return key.execute(f"user:{user.id}", body_hash(body), operation)
