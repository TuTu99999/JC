from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import new_id
from app.models.foundation import Base


class ApprovalPolicy(Base):
    __tablename__ = "approval_policies"
    __table_args__ = (CheckConstraint("required_approvals IN (1, 2)"),)

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), primary_key=True)
    required_approvals: Mapped[int]
    version: Mapped[int]


class ReleaseControl(Base):
    __tablename__ = "release_controls"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    frozen: Mapped[bool] = mapped_column(Boolean)
    version: Mapped[int]
    reason: Mapped[str | None] = mapped_column(Text)
    changed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    changed_at: Mapped[int | None] = mapped_column(BigInteger)


class GroupStatus(StrEnum):
    PENDING = "PENDING"
    PARTIALLY_APPROVED = "PARTIALLY_APPROVED"
    APPROVED = "APPROVED"
    CONSUMED = "CONSUMED"
    INVALIDATED = "INVALIDATED"


class ApprovalGroup(Base):
    __tablename__ = "approval_groups"
    __table_args__ = (
        CheckConstraint("required_count IN (1, 2)"),
        UniqueConstraint("request_id", "revision", name="uq_approval_group_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("release_requests.id"), index=True)
    revision: Mapped[int]
    required_count: Mapped[int]
    policy_version: Mapped[int]
    policy_hash: Mapped[str] = mapped_column(String(64))
    approver_ids: Mapped[list[str]] = mapped_column(JSONB)
    status: Mapped[GroupStatus] = mapped_column(Enum(GroupStatus, name="approval_group_status"))
