from enum import StrEnum
from typing import Any

from sqlalchemy import BigInteger, Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import new_id
from app.models.foundation import Base


class Decision(StrEnum):
    RELEASE = "RELEASE"
    ROLLBACK = "ROLLBACK"
    REVOKE_APPROVAL = "REVOKE_APPROVAL"


class ApprovalStatus(StrEnum):
    ISSUED = "ISSUED"
    CONSUMED = "CONSUMED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"
    INVALIDATED = "INVALIDATED"


class Challenge(Base):
    __tablename__ = "signing_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("release_requests.id"), index=True)
    revision: Mapped[int]
    action: Mapped[Decision] = mapped_column(Enum(Decision, name="signing_decision"))
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id"))
    key_version: Mapped[int]
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    nonce: Mapped[str] = mapped_column(String(64))
    descriptor: Mapped[dict[str, Any]] = mapped_column(JSONB)
    descriptor_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    completed_at: Mapped[int | None] = mapped_column(BigInteger)
    invalidated_at: Mapped[int | None] = mapped_column(BigInteger)
    accepted_counter: Mapped[str | None] = mapped_column(String(20))
    counter_at_creation: Mapped[str] = mapped_column(String(20), server_default="0")
    revokes_approval_id: Mapped[str | None] = mapped_column(ForeignKey("approvals.id"))
    revocation_reason: Mapped[str | None] = mapped_column(Text)


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (UniqueConstraint("request_id", "revision", "approver_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    request_id: Mapped[str] = mapped_column(ForeignKey("release_requests.id"), index=True)
    revision: Mapped[int]
    group_id: Mapped[str | None] = mapped_column(
        ForeignKey("approval_groups.id", name="fk_approval_group")
    )
    approver_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id"))
    key_version: Mapped[int]
    descriptor: Mapped[dict[str, Any]] = mapped_column(JSONB)
    descriptor_hash: Mapped[str] = mapped_column(String(64))
    sign_counter: Mapped[str] = mapped_column(String(20))
    signature_hex: Mapped[str] = mapped_column(String(160))
    status: Mapped[ApprovalStatus] = mapped_column(Enum(ApprovalStatus, name="approval_status"))
    issued_at: Mapped[int] = mapped_column(BigInteger)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    revoked_reason: Mapped[str | None] = mapped_column(Text)
    revoked_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))


class Revocation(Base):
    __tablename__ = "revocations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    approval_id: Mapped[str] = mapped_column(ForeignKey("approvals.id"), unique=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[int] = mapped_column(BigInteger)
