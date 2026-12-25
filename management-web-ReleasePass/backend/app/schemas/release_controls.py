from typing import Literal

from pydantic import Field

from app.models.release_controls import GroupStatus
from app.schemas.inventory import Digest, ExpectedVersion, View


class EnvironmentApprovalPolicy(View):
    environment_id: str
    required_approvals: Literal[1, 2]


class ApprovalPolicyInput(ExpectedVersion):
    environments: list[EnvironmentApprovalPolicy] = Field(max_length=1000)


class ApprovalPolicyView(View):
    project_id: str
    policy_version: int
    environments: list[EnvironmentApprovalPolicy]


class ReleaseControlView(View):
    project_id: str
    frozen: bool
    version: int
    reason: str | None
    changed_by: str | None
    changed_by_username: str | None = None
    changed_at: int | None


class GroupMember(View):
    approver_id: str
    approval_id: str | None
    expires_at: int | None


class ApprovalGroupView(View):
    id: str
    request_id: str
    revision: int
    required_count: int
    signed_count: int
    policy_hash: Digest
    status: GroupStatus
    members: list[GroupMember]
    effective: bool
    effective_reasons: list[str]
