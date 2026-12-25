from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.accounts import Input
from app.schemas.validation import clean_text

CaseStatus = Literal[
    "QUEUED",
    "COLLECTING",
    "ANALYZING",
    "REVIEWING",
    "COMPLETED",
    "PARTIAL",
    "INSUFFICIENT_EVIDENCE",
    "FAILED",
    "CANCELLED",
]
AgentRole = Literal["APK_ENVIRONMENT", "LOG_HISTORY", "REVIEWER"]


class CaseInput(Input):
    description: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=3, max_length=1000),
        AfterValidator(lambda value: clean_text(value, multiline=True)),
    ]


class CaseVersion(Input):
    expected_version: int = Field(ge=1)


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(min_length=1, max_length=8)


class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=1600)
    facts: list[Finding] = Field(max_length=10)
    hypotheses: list[Finding] = Field(max_length=6)
    missing: list[str] = Field(max_length=10)
    recommendations: list[str] = Field(max_length=8)


class AgentView(BaseModel):
    role: AgentRole
    status: str
    rounds: int
    input_tokens: int
    output_tokens: int
    error_code: str | None


class CaseContext(BaseModel):
    project_name: str
    project_id: str
    request_id: str
    requester_id: str
    deployment_id: str
    device_name: str
    package_name: str
    version_name: str
    version_code: str
    deployment_status: str
    artifact_id: str
    baseline_version: str | None
    baseline_deployment_id: str | None
    is_current_deployment: bool


class CaseView(BaseModel):
    id: str
    deployment_id: str
    status: CaseStatus
    version: int
    created_at: int
    updated_at: int
    error_code: str | None
    description: str
    context: CaseContext
    context_changed: bool
    report: AnalysisResult | None
    agents: list[AgentView]
    can_cancel: bool
    can_create: bool
    provider_ready: bool


class CasePage(BaseModel):
    items: list[CaseView]
    total: int
    can_create: bool
    provider_ready: bool
    context: CaseContext


class EvidenceView(BaseModel):
    id: str
    kind: str
    label: str
    captured_at: int
    sha256: str
    content: str


class EvidencePage(BaseModel):
    items: list[EvidenceView]
    total: int


class EvidenceInput(Input):
    kind: Literal["DEVICE", "RUNTIME_LOGS"]
    content: str = Field(max_length=65536)
    captured_at: int = Field(ge=0)


class CollectionResult(Input):
    claim_token: str = Field(min_length=32, max_length=128)
    evidence: list[EvidenceInput] = Field(max_length=2)
    error_code: (
        Literal[
            "EMULATOR_UNAVAILABLE",
            "LOGS_UNAVAILABLE",
            "COLLECTOR_FAILED",
            "CONTEXT_CHANGED",
            "RUNTIME_CONTEXT_MISMATCH",
        ]
        | None
    ) = None


class CollectionView(BaseModel):
    id: str
    case_id: str
    serial: str
    package_name: str
    expected_sha256: str
    expected_version_code: str
    runtime_allowed: bool
    window_start: int
    window_end: int
    claim_token: str
