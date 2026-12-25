"""GitHub Actions builds that ReleasePass pulls into a project's APK store."""

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.foundation import Base
from app.security.fields import EncryptedText


class CiSource(Base):
    __tablename__ = "ci_sources"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    repository: Mapped[str] = mapped_column(String(200))  # owner/name
    artifact_name: Mapped[str] = mapped_column(String(100))
    # Read-only GitHub token (Actions: read). ReleasePass pulls; CI never calls in.
    token: Mapped[str] = mapped_column(EncryptedText("ci_sources.token"))
    connected_at: Mapped[int] = mapped_column(BigInteger)
    last_sync_at: Mapped[int | None] = mapped_column(BigInteger)
    last_error: Mapped[str | None] = mapped_column(String(300))


class CiIdentity(Base):
    """Admin-assigned link from a GitHub account to a Developer of the project."""

    __tablename__ = "ci_identities"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    github_login: Mapped[str] = mapped_column(String(100), primary_key=True)  # lower-case
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class CiBuild(Base):
    __tablename__ = "ci_builds"

    run_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))  # IMPORTED | REJECTED
    reason: Mapped[str | None] = mapped_column(String(300))
    artifact_id: Mapped[str | None] = mapped_column(ForeignKey("artifacts.id"))
    developer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    run_number: Mapped[int] = mapped_column(BigInteger)
    run_url: Mapped[str] = mapped_column(String(500))
    repository: Mapped[str] = mapped_column(String(200))
    commit_sha: Mapped[str] = mapped_column(String(64))
    branch: Mapped[str | None] = mapped_column(String(255))
    actor: Mapped[str] = mapped_column(String(100))
    commit_message: Mapped[str | None] = mapped_column(String(300))
    built_at: Mapped[int] = mapped_column(BigInteger)
    imported_at: Mapped[int] = mapped_column(BigInteger)
