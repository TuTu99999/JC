from sqlalchemy import (
    BigInteger,
    Boolean,
    ForeignKey,
    LargeBinary,
    String,
    UniqueConstraint,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import new_id
from app.models.foundation import Base
from app.security.fields import EncryptedText


class ApkPolicy(Base):
    __tablename__ = "apk_policies"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    package_name: Mapped[str] = mapped_column(String(255))
    certificate_sha256: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(default=1)


class Environment(Base):
    __tablename__ = "environments"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(128))


class Runner(Base):
    __tablename__ = "runners"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(default=1)
    created_at: Mapped[int] = mapped_column(BigInteger)
    last_seen_at: Mapped[int | None] = mapped_column(BigInteger)


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("environment_id", "serial"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"))
    current_deployment_id: Mapped[str | None] = mapped_column(
        ForeignKey("deployments.id", use_alter=True, name="fk_device_current_deployment")
    )
    runner_id: Mapped[str | None] = mapped_column(ForeignKey("runners.id"))
    name: Mapped[str] = mapped_column(String(128))
    serial: Mapped[str] = mapped_column(String(128))


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("project_id", "sha256"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(BigInteger)
    package_name: Mapped[str] = mapped_column(String(255))
    version_name: Mapped[str] = mapped_column(String)
    version_code: Mapped[str] = mapped_column(String(20))
    certificate_sha256: Mapped[str] = mapped_column(String(64))
    permissions: Mapped[list[str]] = mapped_column(JSONB)
    min_sdk: Mapped[int | None]
    target_sdk: Mapped[int | None]
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[int] = mapped_column(BigInteger)
    archived_at: Mapped[int | None] = mapped_column(BigInteger)
    archived_by: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", name="fk_artifacts_archived_by")
    )
    archive_reason: Mapped[str | None] = mapped_column(EncryptedText("artifacts.archive_reason"))
    version: Mapped[int] = mapped_column(server_default=text("1"))

    @property
    def ci(self) -> object | None:
        """The GitHub Actions run this APK was imported from, if any."""
        from sqlalchemy.orm import object_session

        from app.models.ci import CiBuild

        session = object_session(self)
        if session is None:
            return None
        # shortcut: one query per artifact; fine for pages of <=100, batch it if lists grow.
        return session.scalar(
            select(CiBuild)
            .where(CiBuild.artifact_id == self.id, CiBuild.status == "IMPORTED")
            .order_by(CiBuild.run_id.desc())
            .limit(1)
        )
