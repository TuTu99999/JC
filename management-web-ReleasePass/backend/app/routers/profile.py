from hashlib import sha256
from io import BytesIO
from time import time
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from app.errors import ApiError, ErrorCode, FieldError
from app.models.accounts import User
from app.models.cards import Profile
from app.routers.cards import profile_details
from app.routers.deployments import settings_for
from app.routers.inventory import Key, StreamKey, body_hash, check_version, json_response
from app.schemas.cards import ProfileView
from app.schemas.profile import PhotoType, ProfileFields, ProfileInput
from app.security.crypto import decrypt, encrypt
from app.security.tokens import Authenticated, Database
from app.services.accounts import audit
from app.services.cards import get_card

router = APIRouter()
MAX_PHOTO_BYTES = 32 * 1024
MAX_EDGE = 256


def photo_error(status: int, code: ErrorCode, message: str) -> ApiError:
    return ApiError(
        status,
        code,
        message,
        field_errors=[
            FieldError(
                field="photo",
                message=(
                    "Chọn ảnh PNG/JPEG nguyên vẹn; ảnh sau tối ưu tối đa 32 KiB và 256 × 256 pixel."
                ),
            )
        ],
    )


def writable_profile(db: Database, user: User, expected_version: int) -> Profile:
    db.refresh(user, with_for_update=True)
    if not user.active:
        raise ApiError(401, ErrorCode.AUTH_INVALID, "Account is disabled.")
    profile = db.get(Profile, user.id, with_for_update=True)
    check_version(profile.profile_version if profile else 1, expected_version)
    if profile is None:
        profile = Profile(
            user_id=user.id, display_name=user.username, employee_code=user.id, profile_version=1
        )
        db.add(profile)
    return profile


def apply_profile_fields(profile: Profile, fields: ProfileFields) -> None:
    profile.display_name = fields.display_name
    profile.department = fields.department
    profile.email = fields.email
    profile.job_title = fields.job_title


@router.put("/me/profile", response_model=ProfileView)
def sync_profile(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    body: ProfileInput,
) -> Response:
    user = identity.user

    def operation() -> Response:
        profile = writable_profile(db, user, body.expected_version)
        # This DB-only sync changes contact email. On-card identity/photo edits use
        # the staged profile-change flow and require the owner's card proof.
        if (body.display_name, body.department, body.job_title) != (
            profile.display_name,
            profile.department,
            profile.job_title,
        ):
            raise ApiError(
                403,
                ErrorCode.FORBIDDEN,
                "Identity fields are managed by an administrator with card consent.",
            )
        profile.email = body.email
        profile.profile_version += 1
        profile.synced_at = int(time())
        db.flush()
        audit(
            db,
            request,
            user.id,
            "profile.sync",
            "profile",
            user.id,
            payload={"profile_version": profile.profile_version},
        )
        return json_response(profile_details(db, identity))

    return key.execute(f"user:{user.id}", body_hash(body), operation)


def normalize_photo(content: bytes, media_type: str) -> tuple[bytes, PhotoType]:
    response_type: PhotoType
    if media_type == "image/jpeg":
        response_type = "image/jpeg"
        format_name = "JPEG"
    elif media_type == "image/png":
        response_type = "image/png"
        format_name = "PNG"
    else:
        raise photo_error(422, ErrorCode.VALIDATION_ERROR, "Photo must be JPEG or PNG.")
    try:
        with Image.open(BytesIO(content), formats=[format_name]) as original:
            if max(original.size) > MAX_EDGE:
                raise photo_error(413, ErrorCode.PHOTO_TOO_LARGE, "Photo exceeds 256 pixels.")
            if getattr(original, "n_frames", 1) != 1:
                raise photo_error(422, ErrorCode.VALIDATION_ERROR, "Photo must be a single image.")
            original.load()
            mode = "RGB" if format_name == "JPEG" else "RGBA"
            pixels = original.convert(mode)
            image = Image.frombytes(mode, original.size, pixels.tobytes())
            buffer = BytesIO()
            image.save(buffer, format=format_name, optimize=True)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise photo_error(422, ErrorCode.VALIDATION_ERROR, "Invalid photo.") from exc
    result = buffer.getvalue()
    if len(result) > MAX_PHOTO_BYTES:
        raise photo_error(413, ErrorCode.PHOTO_TOO_LARGE, "Normalized photo exceeds 32 KiB.")
    return result, response_type


def photo_context(owner_id: str) -> bytes:
    return f"releasepass.profile.photo.v1:{owner_id}".encode()


@router.put(
    "/me/profile/photo",
    response_model=ProfileView,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                "image/png": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def upload_photo(
    db: Database,
    identity: Authenticated,
    key: StreamKey,
    request: Request,
    expected_version: Annotated[int, Query(ge=1)],
) -> Response:
    buffer = bytearray()
    async for chunk in request.stream():
        if len(buffer) + len(chunk) > MAX_PHOTO_BYTES:
            raise ApiError(413, ErrorCode.PHOTO_TOO_LARGE, "Photo exceeds 32 KiB.")
        buffer.extend(chunk)
    content = bytes(buffer)
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    user = identity.user

    def operation() -> Response:
        normalized, photo_type = normalize_photo(content, media_type)
        profile = writable_profile(db, user, expected_version)
        profile.photo = encrypt(
            settings_for(request).audit_key_bytes,
            normalized,
            photo_context(user.id),
        )
        profile.photo_sha256 = sha256(normalized).hexdigest()
        profile.photo_content_type = photo_type
        profile.profile_version += 1
        profile.synced_at = int(time())
        db.flush()
        audit(
            db,
            request,
            user.id,
            "profile.photo",
            "profile",
            user.id,
            payload={"profile_version": profile.profile_version},
        )
        return json_response(profile_details(db, identity))

    return await run_in_threadpool(
        key.execute,
        f"user:{user.id}",
        sha256(content).digest(),
        operation,
    )


def load_photo(db: Database, request: Request, owner_id: str) -> Response:
    profile = db.get(Profile, owner_id)
    if profile is None or profile.photo is None or profile.photo_content_type is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "Profile photo not found.")
    photo = decrypt(settings_for(request).audit_key_bytes, profile.photo, photo_context(owner_id))
    return Response(
        photo,
        media_type=profile.photo_content_type,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


PHOTO_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {
        "content": {
            "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
            "image/png": {"schema": {"type": "string", "format": "binary"}},
        }
    }
}


@router.get("/me/profile/photo", response_class=Response, responses=PHOTO_RESPONSES)
def own_photo(db: Database, identity: Authenticated, request: Request) -> Response:
    return load_photo(db, request, identity.user.id)


@router.get("/cards/{card_id}/profile/photo", response_class=Response, responses=PHOTO_RESPONSES)
def card_photo(db: Database, identity: Authenticated, request: Request, card_id: str) -> Response:
    card = get_card(db, identity.user, card_id)
    return load_photo(db, request, card.owner_id)
