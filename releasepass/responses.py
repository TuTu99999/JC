from typing import Literal
from pydantic import BaseModel

class TokenResponse(BaseModel): access_token:str; token_type:str; expires_at:int
class UserResponse(BaseModel): id:str; username:str; active:bool; is_admin:bool
class MembershipResponse(BaseModel): project_id:str; role:str
class MeResponse(UserResponse): memberships:list[MembershipResponse]
class ProjectResponse(BaseModel): id:str; name:str
class CardResponse(BaseModel):
    id:str; user_id:str; key_version:int; public_key_hex:str; fingerprint:str
    status:Literal['ACTIVE','REVOKED']; issued_at:int; revoked_at:int|None; reason:str|None
    key_expires_at:int; key_expired_at:int|None
    key_status:Literal['VALID','EXPIRING','EXPIRED','REVOKED']
    key_warning:bool; key_days_remaining:int; replacement_required:bool
    key_activated_at:int; key_validity_days:int
    pin_validity_days:int; pin_changed_at:int; pin_expires_at:int; pin_generation:int
    pin_status:Literal['VALID','EXPIRING','EXPIRED']; pin_change_required:bool
    pin_warning:bool; pin_days_remaining:int
class EnrollmentResponse(BaseModel):
    id:str; card_id:str; user_id:str; key_version:int; expires_at:int; ticket_hex:str; signature_hex:str
    key_validity_days:int
    pin_validity_days:int
class ChallengeResponse(BaseModel): id:str; expires_at:int; ticket_hex:str; signature_hex:str
class CardAuthResponse(BaseModel): card_session_token:str; card_id:str; expires_at:int
class CardAccessResponse(BaseModel): allowed:bool; card_id:str; expires_at:int
class AuditResponse(BaseModel): id:int; actor_id:str|None; action:str; entity_id:str|None; details:str; created_at:int; correlation_id:str


class ArtifactResponse(BaseModel):
    id: str
    project_id: str
    sha256: str
    storage_key: str
    size: int
    package_name: str
    version_name: str
    version_code: str
    certificate_sha256: str
    created_by: str
    created_at: int


class ReleaseRequestResponse(BaseModel):
    id: str
    release_id: str
    project_id: str
    revision: int
    artifact_id: str
    environment_id: str
    device_id: str
    requester_id: str
    approver_id: str
    reason: str
    status: Literal['DRAFT','PENDING_APPROVAL','APPROVED','REJECTED','WITHDRAWN']
    created_at: int
    updated_at: int
    action: int
    from_deployment_id: str | None


class SigningChallengeResponse(BaseModel):
    id: str
    approval_id: str
    request_id: str
    revision: int
    card_id: str
    status: Literal['PENDING','COMPLETED','INVALIDATED']
    expires_at: int
    descriptor_hex: str
    descriptor_hash: str
    descriptor: dict
    ticket_hex: str
    signature_hex: str


class ApprovalResponse(BaseModel):
    id: str
    challenge_id: str
    request_id: str
    revision: int
    card_id: str
    key_version: int
    sign_counter: str
    received_at: int
    expires_at: int
    status: Literal['ISSUED','CONSUMED','REVOKED','EXPIRED','INVALIDATED']
    descriptor_hex: str
    signing_input_hex: str
    signature_hex: str
    descriptor: dict
    effective: bool


class RevocationResponse(BaseModel):
    id: str
    kind: Literal['REVOCATION'] = 'REVOCATION'
    challenge_id: str
    approval_id: str
    card_id: str
    descriptor_hex: str
    signing_input_hex: str
    signature_hex: str
    sign_counter: str
    created_at: int
