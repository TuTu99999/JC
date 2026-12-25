from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.accounts import Input, Name

Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{64}$")]


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PolicyInput(Input):
    package_name: Annotated[
        str,
        StringConstraints(
            min_length=3,
            max_length=255,
            pattern=r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$",
        ),
    ]
    certificate_sha256: Digest
    expected_version: int | None = Field(default=None, ge=1)


class PolicyView(View):
    package_name: str
    certificate_sha256: Digest
    version: int


class NamedInput(Input):
    name: Name


class EnvironmentView(View):
    id: str
    project_id: str
    name: str


class DeviceInput(NamedInput):
    serial: Annotated[str, StringConstraints(pattern=r"^emulator-[0-9]+$", max_length=128)]


class DeviceView(View):
    id: str
    environment_id: str
    runner_id: str | None
    name: str
    serial: str


class RunnerBinding(Input):
    runner_id: str


class ExpectedVersion(Input):
    expected_version: int = Field(strict=True, ge=1)


class RunnerView(View):
    id: str
    name: str
    active: bool
    version: int
    created_at: int
    last_seen_at: int | None


class RunnerTokenView(RunnerView):
    token: str


class CiProvenance(View):
    run_id: int
    run_number: int
    run_url: str
    repository: str
    commit_sha: str
    branch: str | None
    actor: str
    commit_message: str | None
    built_at: int


class ArtifactView(View):
    id: str
    project_id: str
    sha256: Digest
    size: int
    package_name: str
    version_name: str
    version_code: str
    certificate_sha256: Digest
    permissions: list[str]
    min_sdk: int | None
    target_sdk: int | None
    uploaded_by: str
    created_at: int
    ci: CiProvenance | None = None


class ArtifactArchiveView(ArtifactView):
    archived_at: int | None
    archived_by: str | None
    archive_reason: str | None
    version: int
