from hashlib import sha256

from sqlalchemy.orm import Session

from app.errors import ApiError, ErrorCode
from app.models.inventory import ApkPolicy, Artifact
from app.models.releases import ReleaseAction, ReleaseRequest
from app.schemas.inventory import ArtifactView
from app.schemas.verification import Comparison
from app.security.card_signatures import canonical_bytes
from app.services.deployment_state import current_deployment


def version_not_increased(
    release: ReleaseRequest, proposed: Artifact, baseline: Artifact | None
) -> bool:
    """A new release must raise versionCode over the device's current APK, as the stores require.

    Rollback goes back on purpose. Reinstalling the identical APK is allowed.
    """
    if release.action == ReleaseAction.ROLLBACK or baseline is None:
        return False
    new, old = int(proposed.version_code), int(baseline.version_code)
    return new < old or (new == old and proposed.sha256 != baseline.sha256)


def require_version_increased(comparison: Comparison) -> None:
    if "VERSION_NOT_INCREASED" in comparison.policy_warnings:
        raise ApiError(
            409, ErrorCode.APK_VERSION_NOT_INCREASED,
            "APK versionCode must be higher than the version on the device.",
        )


def comparison_for(db: Session, release: ReleaseRequest) -> Comparison:
    current = current_deployment(db, release.device_id)
    proposed = db.get_one(Artifact, release.artifact_id)
    baseline = None
    if current:
        original = db.get_one(ReleaseRequest, current.request_id)
        baseline = db.get_one(Artifact, original.artifact_id)
    policy = db.get(ApkPolicy, release.project_id)
    warnings = []
    if policy is None:
        warnings.append("APK_POLICY_MISSING")
    else:
        if proposed.package_name != policy.package_name:
            warnings.append("PACKAGE_MISMATCH")
        if proposed.certificate_sha256 != policy.certificate_sha256:
            warnings.append("CERTIFICATE_MISMATCH")
    if version_not_increased(release, proposed, baseline):
        warnings.append("VERSION_NOT_INCREASED")
    current_permissions = set(baseline.permissions) if baseline else set()
    proposed_permissions = set(proposed.permissions)
    added = sorted(proposed_permissions - current_permissions)
    version = sha256(
        canonical_bytes(
            {
                "base_deployment_id": current.id if current else None,
                "artifact_sha256": proposed.sha256,
                "request_id": release.id,
                "revision": release.revision,
                "policy_version": policy.version if policy else 0,
            }
        )
    ).hexdigest()
    return Comparison(
        base_deployment_id=current.id if current else None,
        baseline=ArtifactView.model_validate(baseline) if baseline else None,
        proposed=ArtifactView.model_validate(proposed),
        permissions_added=added,
        permissions_removed=sorted(current_permissions - proposed_permissions),
        policy_warnings=[*warnings, *(["PERMISSIONS_ADDED"] if added else [])],
        comparison_version=version,
    )


def require_comparison(db: Session, release: ReleaseRequest, version: str, ack: bool) -> Comparison:
    comparison = comparison_for(db, release)
    if not ack or version != comparison.comparison_version:
        raise ApiError(409, ErrorCode.COMPARISON_STALE, "Review the current APK comparison.")
    require_version_increased(comparison)
    if any(warning != "PERMISSIONS_ADDED" for warning in comparison.policy_warnings):
        raise ApiError(409, ErrorCode.APK_POLICY_MISMATCH, "APK does not match project policy.")
    if release.target_deployment_id is not None and (
        comparison.base_deployment_id != release.base_deployment_id
    ):
        raise ApiError(409, ErrorCode.COMPARISON_STALE, "Rollback base deployment changed.")
    return comparison
