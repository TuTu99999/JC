from enum import StrEnum
from uuid import uuid4

from sqlalchemy import BigInteger, Boolean, Enum, ForeignKey, LargeBinary, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.foundation import Base


def new_id() -> str:
    return str(uuid4())


class Role(StrEnum):
    DEVELOPER = "DEVELOPER"
    APPROVER = "APPROVER"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(128), unique=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    archived_at: Mapped[int | None] = mapped_column(BigInteger)
    card_activation_required: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class LoginSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    revoked_at: Mapped[int | None] = mapped_column(BigInteger)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128))

    approval_policy_version: Mapped[int] = mapped_column(server_default=text("1"))


class Membership(Base):
    __tablename__ = "memberships"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="project_role"), primary_key=True)


class LoginAttempt(Base):
    __tablename__ = "login_attempts"

    username: Mapped[str] = mapped_column(String(128), primary_key=True)
    ip_address: Mapped[str] = mapped_column(String(128), primary_key=True)
    failures: Mapped[int]
    window_started_at: Mapped[int] = mapped_column(BigInteger)
