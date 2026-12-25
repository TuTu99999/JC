from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, StringConstraints

from app.models.releases import ReleaseAction, RequestStatus
from app.schemas.accounts import Input
from app.schemas.cards import Signature
from app.schemas.inventory import View
from app.schemas.release_controls import ApprovalGroupView

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]


class Draft(Input):
    project_id: str
    artifact_id: str
    environment_id: str
    device_id: str
    approver_id: str
    reason: Reason


class Revision(Input):
    revision: int = Field(ge=1)


class SubmissionPrepare(Revision):
    action: Literal["submit", "resubmit"] = "submit"


class SignedSubmission(Revision):
    confirmation_id: UUID
    signature_hex: Signature


class SubmissionChallengeView(View):
    id: str
    request_id: str
    revision: int
    action: Literal["submit", "resubmit"]
    card_id: str
    expires_at: int
    descriptor: dict[str, Any]


class SubmissionTicketView(SubmissionChallengeView):
    ticket_hex: str
    signature_hex: str


class DeveloperConfirmationView(View):
    operation_id: str
    developer_id: str
    card_id: str
    key_version: int
    descriptor_hash: str
    confirmed_at: int


class DraftUpdate(Draft, Revision):
    pass


class Reject(Revision):
    reason: Reason


class RollbackDraft(Input):
    target_deployment_id: str
    approver_id: str
    reason: Reason


class ReleaseView(View):
    id: str
    release_id: str
    project_id: str
    artifact_id: str
    environment_id: str
    device_id: str
    approver_id: str | None
    requester_id: str
    reason: str
    action: ReleaseAction
    status: RequestStatus
    revision: int
    target_deployment_id: str | None
    base_deployment_id: str | None
    created_at: int
    updated_at: int
    approver_ids: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)
    approval_group_id: str | None = None
    approval_group: ApprovalGroupView | None = None
    policy_version: int | None = None
    signed_approver_ids: list[str] = Field(default_factory=list)
    approval_round_invalidated: bool = False
    developer_confirmation: DeveloperConfirmationView | None = None


class DraftV2(Input):
    project_id: str
    artifact_id: str
    environment_id: str
    device_id: str
    approver_ids: list[str] = Field(min_length=1, max_length=2)
    reason: Reason


class DraftUpdateV2(DraftV2, Revision):
    pass


class RollbackDraftV2(Input):
    target_deployment_id: str
    approver_ids: list[str] = Field(min_length=1, max_length=2)
    reason: Reason


class ArtifactArchiveInput(Input):
    reason: Reason
    expected_version: int | None = Field(default=None, ge=1)


class ReleasePage(View):
    items: list[ReleaseView]
    total: int


class DeploymentWorkCounts(View):
    started: int
    unknown: int


class CardWarningCounts(View):
    key: int
    pin: int


class ProjectWorkSummary(View):
    assigned_to_me_pending: int
    my_requests_by_status: dict[RequestStatus, int]
    deployments: DeploymentWorkCounts
    card_warnings: CardWarningCounts
