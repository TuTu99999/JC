"""Durable, encrypted diagnostic jobs; never a deployment authorization source."""

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, LargeBinary, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.accounts import new_id
from app.models.foundation import Base
from app.security.fields import EncryptedText

ACTIVE_STATES = ("QUEUED", "COLLECTING", "ANALYZING", "REVIEWING")


class DiagnosticCase(Base):
    __tablename__ = "diagnostic_cases"
    __table_args__ = (
        Index(
            "uq_diagnostic_active_deployment",
            "deployment_id",
            unique=True,
            postgresql_where=text("status IN ('QUEUED','COLLECTING','ANALYZING','REVIEWING')"),
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    deployment_id: Mapped[str] = mapped_column(ForeignKey("deployments.id"), index=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    runner_id: Mapped[str] = mapped_column(ForeignKey("runners.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str] = mapped_column(EncryptedText("diagnostic_cases.description"))
    snapshot: Mapped[str] = mapped_column(EncryptedText("diagnostic_cases.snapshot"))
    report: Mapped[str | None] = mapped_column(EncryptedText("diagnostic_cases.report"))
    status: Mapped[str] = mapped_column(String(32), index=True)
    error_code: Mapped[str | None] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[int] = mapped_column(BigInteger)
    deadline: Mapped[int] = mapped_column(BigInteger)
    lease_owner: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[int] = mapped_column(BigInteger, default=0)


class DiagnosticAgentRun(Base):
    __tablename__ = "diagnostic_agent_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_cases.id"), index=True)
    role: Mapped[str] = mapped_column(String(24))
    status: Mapped[str] = mapped_column(String(24))
    model: Mapped[str] = mapped_column(String(128))
    rounds: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reserved_tokens: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[int] = mapped_column(BigInteger)
    finished_at: Mapped[int | None] = mapped_column(BigInteger)
    error_code: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[str | None] = mapped_column(EncryptedText("diagnostic_agent_runs.result"))


class DiagnosticEvidence(Base):
    __tablename__ = "diagnostic_evidence"
    __table_args__ = (Index("uq_diagnostic_evidence_key", "case_id", "kind", unique=True),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_cases.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(128))
    captured_at: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    content: Mapped[str] = mapped_column(EncryptedText("diagnostic_evidence.content"))


class DiagnosticToolCall(Base):
    __tablename__ = "diagnostic_tool_calls"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_cases.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_agent_runs.id"))
    name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[int] = mapped_column(BigInteger)
    arguments: Mapped[str] = mapped_column(EncryptedText("diagnostic_tool_calls.arguments"))


class DiagnosticCollectionTask(Base):
    __tablename__ = "diagnostic_collection_tasks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    case_id: Mapped[str] = mapped_column(ForeignKey("diagnostic_cases.id"), unique=True)
    runner_id: Mapped[str] = mapped_column(ForeignKey("runners.id"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    claim_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    lease_until: Mapped[int] = mapped_column(BigInteger, default=0)
