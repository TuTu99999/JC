"""PIN/ECC-authorized administration of encrypted on-card profiles."""

import base64
from hashlib import sha256
from io import BytesIO
from secrets import token_bytes
from typing import Any
from uuid import uuid4

from PIL import Image
from pydantic import Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.card_wire import card_v3, protocol
from app.config import Settings
from app.errors import ApiError, ErrorCode, FieldError
from app.models.cards import Card, Enrollment, Profile, ProfileChange, ProfileChangeStatus
from app.models.oracle import OracleOperation
from app.schemas.accounts import Input
from app.schemas.validation import CardEmail, CardEmployeeCode, CardName, CardText
from app.security.crypto import decrypt, encrypt
from app.security.policy import Action, require_system_capability
from app.security.tokens import Identity
from app.services.cards import get_card, get_key, require_active_card
from app.services.oracle_crypto import seal, sign_ticket, unseal, verify
from app.services.oracle_state import create_operation, now, operation, state

wire: Any = protocol
v3: Any = card_v3
PROTECTED_FIELDS = ("employee_code", "display_name", "department", "job_title")


def require_profile_writer(db: Session, identity: Identity, card_id: str) -> None:
    """Admin, or the owner adding their photo right after issuing their own card."""
    user = identity.user
    if db.scalar(
        select(Enrollment.id).where(
            Enrollment.card_id == card_id,
            Enrollment.user_id == user.id,
            Enrollment.admin_id == user.id,
            Enrollment.completed_at >= now() - 900,
        )
    ):
        return
    require_system_capability(user, Action.ADMIN_CARDS)


class CardProfile(Input):
    display_name: CardName
    employee_code: CardEmployeeCode
    email: CardEmail = ""
    department: CardText = ""
    job_title: CardText = ""


class ProfilePhoto(Input):
    mime_type: str = Field(pattern=r"^image/(png|jpeg)$")
    image_base64: str = Field(min_length=4, max_length=42668)


class ProfileAccess(Input):
    profile: CardProfile | None = None
    photo: ProfilePhoto | None = None
    expected_version: int | None = Field(default=None, ge=1)
    reason: str = Field(min_length=1, max_length=500)


def photo_bytes(photo: dict[str, Any]) -> bytes:
    try:
        raw = base64.b64decode(photo["image_base64"], validate=True)
        magic = b"\x89PNG\r\n\x1a\n" if photo["mime_type"] == "image/png" else b"\xff\xd8\xff"
        if not 1 <= len(raw) <= 32000 or not raw.startswith(magic):
            raise ValueError()
        # Decode the actual image; preserve its bytes so card and DB hashes agree.
        with Image.open(BytesIO(raw)) as image:
            if image.format not in ("PNG", "JPEG") or image.width > 4096 or image.height > 4096:
                raise ValueError()
            if (image.format == "PNG") != (photo["mime_type"] == "image/png"):
                raise ValueError()
            image.verify()
        return raw
    except (ValueError, OSError, KeyError, Image.DecompressionBombError) as exc:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Invalid PNG/JPEG or size > 32000 bytes.",
            field_errors=[
                FieldError(
                    field="photo",
                    message="Chọn ảnh PNG/JPEG hợp lệ, sau tối ưu tối đa 32.000 byte.",
                )
            ],
        ) from exc


def profile_values(profile: Profile) -> dict[str, str]:
    return {name: getattr(profile, name) or "" for name in (*PROTECTED_FIELDS, "email")}


def validate_profile(db: Session, owner_id: str, fields: dict[str, Any]) -> None:
    # Validate again at the persistence boundary, including signed sync paths.
    try:
        validated = CardProfile.model_validate(fields)
    except ValidationError as exc:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Invalid profile.",
            field_errors=[
                FieldError(
                    field=".".join(map(str, issue["loc"])), message="Dữ liệu hồ sơ chưa hợp lệ."
                )
                for issue in exc.errors()
            ],
        ) from exc
    if validated.model_dump() != fields:
        raise ApiError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Profile must be normalized before signing.",
            field_errors=[
                FieldError(
                    field="profile", message="Kiểm tra và chuẩn hóa hồ sơ trước khi ghi thẻ."
                )
            ],
        )
    try:
        v3.profile(fields)
    except ValueError as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Profile exceeds card capability.") from exc
    if db.scalar(
        select(Profile.user_id).where(
            Profile.employee_code == fields["employee_code"], Profile.user_id != owner_id
        )
    ):
        raise ApiError(
            409,
            ErrorCode.INVALID_STATE,
            "Employee code already belongs to another user.",
            field_errors=[
                FieldError(
                    field="employee_code", message="Mã nhân viên đã được dùng cho tài khoản khác."
                )
            ],
        )


def store_profile(db: Session, owner_id: str, fields: dict[str, Any]) -> Profile:
    validate_profile(db, owner_id, fields)
    row = db.get(Profile, owner_id, with_for_update=True)
    if row is None:
        row = Profile(
            user_id=owner_id,
            employee_code=fields["employee_code"],
            display_name=fields["display_name"],
        )
        db.add(row)
        row.profile_version = 0
    for name, value in fields.items():
        setattr(row, name, value if name in ("employee_code", "display_name") else value or None)
    row.profile_version += 1
    row.synced_at = now()
    db.flush()
    return row


def pending_change(
    db: Session, identity: Identity, change_id: str
) -> tuple[ProfileChange, Card, Profile]:
    """Resolve server-staged consent without granting arbitrary owner edits."""
    from app.routers.profile_changes import change_content, content_hash
    from app.security.policy import require_cardholder

    candidate = db.get(ProfileChange, change_id)
    if candidate is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Profile change not found.")
    db.refresh(identity.user, with_for_update=True)
    card = get_card(db, identity.user, candidate.card_id, owner_only=True)
    db.refresh(card, with_for_update=True)
    db.refresh(candidate, with_for_update=True)
    require_cardholder(db, identity.user, card)
    profile = db.get(Profile, card.owner_id, with_for_update=True)
    if (
        profile is None
        or candidate.status != ProfileChangeStatus.PENDING
        or candidate.expires_at <= now()
        or candidate.key_version != card.key_version
        or candidate.profile_version != profile.profile_version
        or content_hash(change_content(candidate)) != candidate.content_hash
    ):
        raise ApiError(409, ErrorCode.PROFILE_CHANGE_INVALID, "Consent is expired or stale.")
    return candidate, card, profile


def prepare_change(
    db: Session, settings: Settings, identity: Identity, change_id: str
) -> dict[str, Any]:
    change, card, profile = pending_change(db, identity, change_id)
    desired = profile_values(profile)
    desired.update({key: value or "" for key, value in (change.fields or {}).items()})
    image = None
    if change.photo is not None:
        raw = decrypt(
            settings.audit_key_bytes,
            change.photo,
            f"releasepass.profile.photo.v1:{card.owner_id}".encode(),
        )
        if sha256(raw).hexdigest() != change.photo_sha256:
            raise ApiError(409, ErrorCode.PROFILE_CHANGE_INVALID, "Photo content changed.")
        image = ProfilePhoto(
            mime_type=change.photo_content_type or "",
            image_base64=base64.b64encode(raw).decode(),
        )
    body = ProfileAccess(
        profile=CardProfile(**desired),
        photo=image,
        expected_version=change.profile_version,
        reason="Owner confirms profile change",
    )
    result = prepare_access(db, settings, identity, card.id, body, change_id=change.id)
    return {
        **result,
        "card_id": card.id,
        "profile": desired,
        "photo": image.model_dump() if image else None,
    }


def prepare_access(
    db: Session,
    settings: Settings,
    identity: Identity,
    card_id: str,
    body: ProfileAccess,
    *,
    change_id: str | None = None,
) -> dict[str, Any]:
    if change_id is None:
        require_profile_writer(db, identity, card_id)
    else:
        change, expected_card, _ = pending_change(db, identity, change_id)
        if expected_card.id != card_id:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Consent belongs to another card.")
    card = get_card(db, identity.user, card_id)
    db.refresh(card, with_for_update=True)
    state(db, card.id)
    require_active_card(db, card)
    profile = db.get(Profile, card.owner_id, with_for_update=True)
    version = profile.profile_version if profile else 1
    if body.profile is not None:
        if body.expected_version != version:
            raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Reload profile before editing.")
        validate_profile(db, card.owner_id, body.profile.model_dump())
    if body.photo:
        if body.profile is None:
            raise ApiError(
                422, ErrorCode.VALIDATION_ERROR, "Photo update needs a complete profile."
            )
        photo_bytes(body.photo.model_dump())
    key = get_key(db, card.id, card.key_version)
    expires = min(now() + 300, identity.session.expires_at, card.pin_expires_at, key.expires_at)
    ticket = wire.auth_ticket(
        str(uuid4()), card.id, card.owner_id, expires, token_bytes(32), identity.session.token_hash
    )
    finish = wire.auth_ticket(
        str(uuid4()), card.id, card.owner_id, expires, token_bytes(32), identity.session.token_hash
    )
    row = create_operation(
        db,
        settings,
        identity,
        card.id,
        "PROFILE_EDIT",
        ticket,
        expires,
        key_version=card.key_version,
        profile_version=version,
        desired=body.model_dump(mode="json"),
        finish_ticket_hex=finish.hex(),
        profile_change_id=change_id,
    )
    db.flush()
    return {
        "id": row.id,
        "profile_version": version,
        "expires_at": expires,
        **sign_ticket(settings, ticket),
    }


def access_operation(
    db: Session, settings: Settings, identity: Identity, edit_id: str
) -> tuple[OracleOperation, dict[str, Any], Card]:
    candidate = db.get(OracleOperation, edit_id)
    if candidate is None or candidate.kind != "PROFILE_EDIT":
        raise ApiError(409, ErrorCode.INVALID_STATE, "Profile operation unavailable.")
    staged = unseal(settings, "operation", candidate.id, candidate.payload)
    if staged.get("profile_change_id"):
        change, expected_card, _ = pending_change(db, identity, staged["profile_change_id"])
        if expected_card.id != candidate.card_id:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Consent belongs to another card.")
    else:
        require_profile_writer(db, identity, candidate.card_id)
    # Match the generic grant route's lock order: card -> operation -> profile.
    # Otherwise concurrent grant/complete requests could deadlock.
    card = get_card(db, identity.user, candidate.card_id)
    db.refresh(card, with_for_update=True)
    db.refresh(candidate, with_for_update=True)
    row, data = operation(db, settings, identity, edit_id, "PROFILE_EDIT")
    require_active_card(db, card)
    if card.key_version != data["key_version"]:
        raise ApiError(409, ErrorCode.INVALID_STATE, "Card key changed.")
    profile = db.get(Profile, card.owner_id, with_for_update=True)
    if (profile.profile_version if profile else 1) != data["profile_version"]:
        raise ApiError(409, ErrorCode.VERSION_CONFLICT, "Profile changed; read it again.")
    return row, data, card


def approve_access(
    db: Session, settings: Settings, identity: Identity, edit_id: str, signature: str
) -> dict[str, Any]:
    row, data, card = access_operation(db, settings, identity, edit_id)
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        signature,
        wire.AUTH_PROOF_DOMAIN + bytes.fromhex(data["ticket_hex"]),
    )
    data["approved"] = True
    row.payload = seal(settings, "operation", row.id, data)
    return {"approved": True, **sign_ticket(settings, bytes.fromhex(data["finish_ticket_hex"]))}


def authorize_edit_grant(
    db: Session, settings: Settings, identity: Identity, card_id: str, body: Any
) -> None:
    row, data, card = access_operation(db, settings, identity, str(body.profile_edit_id))
    if card.id != card_id or not data.get("approved"):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Owner PIN/ECC approval required.")
    try:
        raw = bytes.fromhex(body.payload_hex or "")
    except ValueError as exc:
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Invalid APDU payload.") from exc
    if sha256(raw).hexdigest() != body.payload_sha256.lower():
        raise ApiError(403, ErrorCode.FORBIDDEN, "Payload does not match its hash.")
    desired = data["desired"]
    op = body.operation
    allowed = (op == 0x30 and raw == b"") or (op == 0x60 and raw == b"")
    allowed |= op == 0x64 and len(raw) == 2
    if desired["profile"] and op == 0x31:
        allowed = raw == v3.profile(desired["profile"])
        if allowed:
            data["profile_granted"] = True
    if desired["photo"]:
        photo = photo_bytes(desired["photo"])
        if op == 0x61:
            metadata = (
                len(photo).to_bytes(2, "big")
                + bytes([2 if desired["photo"]["mime_type"] == "image/png" else 1])
                + sha256(photo).digest()
            )
            allowed = raw == metadata
        if op == 0x62 and len(raw) >= 18:
            upload = raw[:16].hex()
            index = int.from_bytes(raw[16:18], "big")
            if data.get("upload_id") in (None, upload) and index * 1000 < len(photo):
                allowed = raw[18:] == photo[index * 1000 : (index + 1) * 1000]
                if allowed:
                    data["upload_id"] = upload
                    data["photo_chunks"] = sorted(set(data.get("photo_chunks", [])) | {index})
        if op == 0x63:
            allowed = (
                raw.hex() == data.get("upload_id")
                and len(data.get("photo_chunks", [])) == (len(photo) + 999) // 1000
            )
            if allowed:
                data["photo_granted"] = True
        if op == 0x65:
            allowed = raw == b""
    if not allowed:
        raise ApiError(
            403, ErrorCode.FORBIDDEN, "Operation differs from Admin-approved profile/photo."
        )
    row.payload = seal(settings, "operation", row.id, data)


def complete_access(
    db: Session, settings: Settings, identity: Identity, edit_id: str, signature: str
) -> dict[str, Any]:
    row, data, card = access_operation(db, settings, identity, edit_id)
    if not data.get("approved"):
        raise ApiError(403, ErrorCode.FORBIDDEN, "Owner approval required.")
    verify(
        get_key(db, card.id, card.key_version).public_key_hex,
        signature,
        wire.AUTH_PROOF_DOMAIN + bytes.fromhex(data["finish_ticket_hex"]),
    )
    desired = data["desired"]
    if desired["profile"]:
        if not data.get("profile_granted") or (desired["photo"] and not data.get("photo_granted")):
            raise ApiError(409, ErrorCode.INVALID_STATE, "Card writes are incomplete.")
        profile = store_profile(db, card.owner_id, desired["profile"])
        if desired["photo"]:
            raw = photo_bytes(desired["photo"])
            profile.photo = encrypt(
                settings.audit_key_bytes,
                raw,
                f"releasepass.profile.photo.v1:{card.owner_id}".encode(),
            )
            profile.photo_sha256 = sha256(raw).hexdigest()
            profile.photo_content_type = desired["photo"]["mime_type"]
    row.consumed_at = now()
    if data.get("profile_change_id"):
        change = db.get_one(ProfileChange, data["profile_change_id"], with_for_update=True)
        change.status = ProfileChangeStatus.COMPLETED
        change.completed_at = now()
        change.completed_session_id = identity.session.id
    final_profile = db.get(Profile, card.owner_id)
    return {
        "completed": True,
        "card_id": card.id,
        "owner_id": card.owner_id,
        "profile_version": final_profile.profile_version if final_profile else 1,
    }
