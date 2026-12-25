"""Admin profile edits require a fresh owner-PIN/ECC proof from the card."""

from hashlib import sha256
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.errors import ApiError, ErrorCode
from app.models.cards import Enrollment, Profile
from app.models.oracle import OracleOperation
from app.routers.inventory import Key, body_hash
from app.routers.oracle import Proof, enabled
from app.security.tokens import Authenticated, CardEnroller, Database
from app.services import card_profiles as service
from app.services.accounts import audit
from app.services.cards import get_card
from app.services.oracle_crypto import seal, unseal
from app.services.oracle_state import now

router = APIRouter(prefix="/oracle", dependencies=[Depends(enabled)], tags=["Card profiles"])


class EnrollmentProfile(service.CardProfile):
    photo: service.ProfilePhoto | None = None


@router.post("/cards/enrollments/{enrollment_id}/profile")
def enrollment_profile(
    db: Database,
    admin: CardEnroller,
    key: Key,
    request: Request,
    enrollment_id: str,
    body: EnrollmentProfile,
) -> Response:
    def operation() -> Response:
        enrollment = db.get(Enrollment, enrollment_id, with_for_update=True)
        if enrollment is None or enrollment.admin_id != admin.id:
            raise ApiError(403, ErrorCode.FORBIDDEN, "Enrollment belongs to another Admin.")
        if enrollment.completed_at or enrollment.expires_at <= now():
            raise ApiError(409, ErrorCode.INVALID_STATE, "Enrollment is closed.")
        values = body.model_dump(exclude={"photo"})
        service.validate_profile(db, enrollment.user_id, values)
        if body.photo:
            service.photo_bytes(body.photo.model_dump())
        row = db.scalar(
            select(OracleOperation)
            .where(OracleOperation.kind == "ENROLL", OracleOperation.card_id == enrollment.card_id)
            .with_for_update()
        )
        if row is None:
            raise ApiError(409, ErrorCode.INVALID_STATE, "Enrollment metadata unavailable.")
        settings = request.app.state.settings
        data = unseal(settings, "operation", row.id, row.payload)
        if data.get("initial_profile") not in (None, values):
            raise ApiError(
                409, ErrorCode.INVALID_STATE, "Create a new enrollment to change its profile."
            )
        data["initial_profile"] = values
        data["initial_photo"] = body.photo.model_dump() if body.photo else None
        row.payload = seal(settings, "operation", row.id, data)
        audit(db, request, admin.id, "oracle.enrollment.profile", "card", enrollment.card_id)
        return JSONResponse({"prepared": True})

    return key.execute(f"user:{admin.id}", body_hash(body), operation)


@router.get("/cards/{card_id}/managed-profile")
def managed_profile(db: Database, identity: Authenticated, card_id: str) -> dict[str, Any]:
    service.require_profile_writer(db, identity, card_id)
    card = get_card(db, identity.user, card_id)
    profile = db.get(Profile, card.owner_id)
    return {
        "profile": service.profile_values(profile) if profile else None,
        "profile_version": profile.profile_version if profile else 1,
    }


@router.post("/cards/{card_id}/profile-access")
def prepare(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    card_id: str,
    body: service.ProfileAccess,
) -> Response:
    def operation() -> Response:
        result = service.prepare_access(db, request.app.state.settings, identity, card_id, body)
        audit(
            db,
            request,
            identity.user.id,
            "oracle.profile.prepare",
            "card",
            card_id,
            payload={
                "operation_id": result["id"],
                "reason": body.reason,
                "writes_profile": body.profile is not None,
                "writes_photo": body.photo is not None,
            },
        )
        return JSONResponse(result)

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/profile-access/{operation_id}/authenticate")
def authenticate(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    operation_id: str,
    body: Proof,
) -> Response:
    def operation() -> Response:
        result = service.approve_access(
            db, request.app.state.settings, identity, operation_id, body.signature_hex
        )
        audit(
            db,
            request,
            identity.user.id,
            "oracle.profile.owner_consent",
            "profile_operation",
            operation_id,
        )
        return JSONResponse(result)

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/profile-access/{operation_id}/complete")
def complete(
    db: Database,
    identity: Authenticated,
    key: Key,
    request: Request,
    operation_id: str,
    body: Proof,
) -> Response:
    def operation() -> Response:
        result = service.complete_access(
            db, request.app.state.settings, identity, operation_id, body.signature_hex
        )
        audit(
            db,
            request,
            identity.user.id,
            "oracle.profile.complete",
            "card",
            result["card_id"],
            payload={
                "operation_id": operation_id,
                "owner_id": result["owner_id"],
                "profile_version": result["profile_version"],
            },
        )
        return JSONResponse(result)

    return key.execute(f"user:{identity.user.id}", body_hash(body), operation)


@router.post("/profile-changes/{change_id}/prepare")
def prepare_change(
    db: Database, identity: Authenticated, key: Key, request: Request, change_id: str
) -> Response:
    def operation() -> Response:
        result = service.prepare_change(db, request.app.state.settings, identity, change_id)
        audit(
            db,
            request,
            identity.user.id,
            "oracle.profile.consent.prepare",
            "profile_change",
            change_id,
        )
        return JSONResponse(result)

    return key.execute(f"user:{identity.user.id}", sha256(change_id.encode()).digest(), operation)
