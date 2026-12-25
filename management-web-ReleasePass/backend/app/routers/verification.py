from hashlib import sha256

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool

from app.errors import ApiError, ErrorCode
from app.routers.deployments import settings_for
from app.routers.inventory import StreamKey, json_response
from app.routers.releases import get_release
from app.schemas.verification import Comparison, Verification
from app.security.tokens import Authenticated, Database
from app.services.accounts import audit
from app.services.comparison import comparison_for
from app.services.verification import verify_release

router = APIRouter()


@router.get("/release-requests/{request_id}/comparison")
def comparison(db: Database, identity: Authenticated, request_id: str) -> Comparison:
    return comparison_for(db, get_release(db, identity.user, request_id))


@router.get("/release-requests/{request_id}/verification")
def verification(
    db: Database,
    identity: Authenticated,
    request: Request,
    request_id: str,
) -> Verification:
    release = get_release(db, identity.user, request_id)
    return verify_release(db, settings_for(request), release)


@router.post(
    "/release-requests/{request_id}/verification-tests",
    response_model=Verification,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
            },
        }
    },
)
async def verification_test(
    db: Database,
    identity: Authenticated,
    key: StreamKey,
    request: Request,
    request_id: str,
) -> Response:
    settings = settings_for(request)
    if settings.app_env not in {"dev", "lab"}:
        raise ApiError(
            403, ErrorCode.FORBIDDEN, "APK verification tests require a dev or lab environment."
        )
    release = await run_in_threadpool(get_release, db, identity.user, request_id)
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/octet-stream":
        raise ApiError(422, ErrorCode.VALIDATION_ERROR, "Expected application/octet-stream.")
    digest = sha256()
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > settings.max_apk_bytes:
            raise ApiError(413, ErrorCode.APK_TOO_LARGE, "APK exceeds upload limit.")
        digest.update(chunk)

    def operation() -> Response:
        result = verify_release(db, settings, release, digest.hexdigest())
        audit(
            db,
            request,
            identity.user.id,
            "verification.test",
            "release_request",
            release.id,
            release.project_id,
            {"artifact_hash_valid": result.artifact_hash_valid.ok},
        )
        return json_response(result)

    return await run_in_threadpool(
        key.execute, f"user:{identity.user.id}", digest.digest(), operation
    )
