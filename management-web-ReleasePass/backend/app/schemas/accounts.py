from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.models.accounts import Role
from app.schemas.validation import clean_text
from app.security.policy import Action

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def normalize_text(cls, value: object, info: ValidationInfo) -> object:
        # Never trim or normalize secrets, signatures, ciphertext or protocol data.
        if isinstance(value, str) and info.field_name in {
            "username",
            "name",
            "display_name",
            "employee_code",
            "department",
            "job_title",
            "email",
            "reason",
            "package_name",
            "serial",
        }:
            return clean_text(value, multiline=info.field_name == "reason")
        if isinstance(value, str) and info.field_name and info.field_name.endswith("_id"):
            if not value.strip() or len(value) > 128:
                raise ValueError("Vui lòng chọn mã tham chiếu hợp lệ.")
        return value

    @field_validator("*", mode="after")
    @classmethod
    def validate_new_secret(cls, value: object, info: ValidationInfo) -> object:
        if (
            isinstance(value, SecretStr)
            and (
                info.field_name == "new_password"
                or info.field_name == "password"
                and cls.__name__ == "UserCreate"
            )
            and not value.get_secret_value().strip()
        ):
            raise ValueError("Mật khẩu không được chỉ chứa khoảng trắng.")
        return value


class Credentials(Input):
    username: Name
    password: SecretStr = Field(min_length=1, max_length=1024)


class UserCreate(Credentials):
    username: Annotated[
        str,
        StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$"),
    ]
    password: SecretStr = Field(min_length=10, max_length=1024)


class PasswordChange(Input):
    current_password: SecretStr = Field(min_length=1, max_length=1024)
    new_password: SecretStr = Field(min_length=10, max_length=1024)


class AdminPasswordReset(Input):
    new_password: SecretStr = Field(min_length=10, max_length=1024)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class AccountArchive(Input):
    username: Name
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class LoginResult(BaseModel):
    token: str
    expires_at: int


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    active: bool
    is_admin: bool
    archived_at: int | None = None


class UserState(Input):
    active: bool


class ProjectInput(Input):
    name: Name


class ProjectView(ProjectInput):
    model_config = ConfigDict(from_attributes=True)

    id: str


class MembershipInput(Input):
    user_id: str
    role: Role


class MembershipView(BaseModel):
    project_id: str
    project_name: str
    role: Role


class MemberView(BaseModel):
    id: str
    username: str
    display_name: str | None = None
    roles: list[Role]


class ProjectAccessView(BaseModel):
    project_id: str
    project_name: str
    roles: list[Role]
    capabilities: list[Action]


class MeView(UserView):
    card_activation_required: bool = False
    activation_card_id: str | None = None
    memberships: list[MembershipView]
    projects: list[ProjectAccessView]
    system_capabilities: list[Action]


class UserDetail(UserView):
    memberships: list[MembershipView]
    has_active_card: bool
