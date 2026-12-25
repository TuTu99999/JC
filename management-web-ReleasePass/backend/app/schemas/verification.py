from app.schemas.approvals import Descriptor
from app.schemas.inventory import ArtifactView, Digest, View


class Comparison(View):
    base_deployment_id: str | None
    baseline: ArtifactView | None
    proposed: ArtifactView
    permissions_added: list[str]
    permissions_removed: list[str]
    policy_warnings: list[str]
    comparison_version: Digest


class Check(View):
    ok: bool
    reason: str | None


class Evidence(View):
    descriptor: Descriptor
    descriptor_hash: Digest
    artifact_sha256: Digest
    key_version: int
    fingerprint: Digest
    sign_counter: str
    signature_hex: str


class Verification(View):
    signature_valid: Check
    descriptor_matches_request: Check
    artifact_hash_valid: Check
    quorum_met: Check
    card_key_pin_valid: Check
    approval_status: Check
    project_frozen: Check
    checked_at: int
    can_deploy: bool
    evidence: list[Evidence]
