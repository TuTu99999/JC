import json
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models.diagnostics import (
    ACTIVE_STATES,
    DiagnosticCase,
    DiagnosticEvidence,
    DiagnosticToolCall,
)
from app.models.inventory import Artifact
from app.models.releases import Deployment, ReleaseRequest
from app.services.diagnostics import service as svc
from app.services.diagnostics.provider import DiagnosticFailure
from app.services.diagnostics.redaction import redact
from app.services.maintenance import allow_mutation


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceArgs(NoArgs):
    evidence_ids: list[str] = Field(min_length=1, max_length=8)


class LogArgs(NoArgs):
    start_line: int = Field(ge=0, le=10000)
    limit: int = Field(ge=1, le=200)


class SearchArgs(NoArgs):
    query: str = Field(min_length=1, max_length=120)


TOOL_ARGS: dict[str, type[BaseModel]] = {
    "get_deployment_context": NoArgs,
    "get_apk_comparison": NoArgs,
    "get_device_observation": NoArgs,
    "get_install_evidence": NoArgs,
    "get_runtime_logs": LogArgs,
    "search_project_incidents": SearchArgs,
    "read_evidence": EvidenceArgs,
}
TOOLS_BY_ROLE = {
    "APK_ENVIRONMENT": (
        "get_deployment_context",
        "get_apk_comparison",
        "get_device_observation",
        "read_evidence",
    ),
    "LOG_HISTORY": (
        "get_deployment_context",
        "get_install_evidence",
        "get_runtime_logs",
        "search_project_incidents",
        "read_evidence",
    ),
    "REVIEWER": ("read_evidence",),
}


def definitions(role: str) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "name": name,
            "description": name.replace("_", " "),
            "parameters": TOOL_ARGS[name].model_json_schema(),
            "strict": True,
        }
        for name in TOOLS_BY_ROLE[role]
    ]


def checked_case(db: Session, case_id: str, owner: str) -> DiagnosticCase:
    case = db.get_one(DiagnosticCase, case_id, with_for_update=True)
    svc.assert_actor(db, case)
    if case.status not in ACTIVE_STATES or case.lease_owner != owner:
        raise DiagnosticFailure("CASE_STOPPED")
    if svc.now() >= case.deadline:
        raise DiagnosticFailure("BUDGET_EXHAUSTED")
    return case


class ToolGateway:
    def __init__(
        self, engine: Engine, settings: Settings, case_id: str, run_id: str, owner: str, role: str
    ):
        self.engine, self.settings = engine, settings
        self.case_id, self.run_id, self.owner, self.role = case_id, run_id, owner, role
        self.seen: set[str] = set()

    def call(self, name: str, arguments: str) -> dict[str, Any]:
        if name not in TOOLS_BY_ROLE[self.role] or len(arguments) > 3000:
            raise DiagnosticFailure("TOOL_NOT_ALLOWED")
        try:
            args = TOOL_ARGS[name].model_validate_json(arguments).model_dump()
        except ValidationError:
            raise DiagnosticFailure("TOOL_ARGUMENT_INVALID") from None
        try:
            with allow_mutation(self.engine), Session(self.engine) as db, db.begin():
                case = checked_case(db, self.case_id, self.owner)
                count = (
                    db.scalar(
                        select(func.count())
                        .select_from(DiagnosticToolCall)
                        .where(
                            DiagnosticToolCall.case_id == case.id,
                        )
                    )
                    or 0
                )
                if count >= self.settings.diagnostics_max_tool_calls:
                    raise DiagnosticFailure("TOOL_BUDGET_EXHAUSTED")
                result = self._execute(db, case, name, args)
                db.add(
                    DiagnosticToolCall(
                        case_id=case.id,
                        run_id=self.run_id,
                        name=name,
                        status="COMPLETED",
                        created_at=svc.now(),
                        arguments=redact(json.dumps(args)),
                    )
                )
                return result
        except ApiError as exc:
            raise DiagnosticFailure(
                "ACCESS_REVOKED" if exc.status == 403 else "TOOL_UNAVAILABLE"
            ) from None

    def _execute(
        self, db: Session, case: DiagnosticCase, name: str, args: dict[str, Any]
    ) -> dict[str, Any]:
        if name == "search_project_incidents":
            snap = svc.unpack(case.snapshot)
            previous = db.scalars(
                select(DiagnosticCase)
                .join(
                    Deployment,
                    DiagnosticCase.deployment_id == Deployment.id,
                )
                .join(ReleaseRequest, Deployment.request_id == ReleaseRequest.id)
                .join(
                    Artifact,
                    ReleaseRequest.artifact_id == Artifact.id,
                )
                .where(
                    DiagnosticCase.project_id == case.project_id,
                    DiagnosticCase.id != case.id,
                    DiagnosticCase.status.in_(("COMPLETED", "PARTIAL")),
                    Artifact.package_name == snap["package_name"],
                    DiagnosticCase.report.is_not(None),
                )
                .order_by(DiagnosticCase.created_at.desc())
                .limit(10)
            ).all()
            query = str(args["query"]).casefold()
            found = [
                {"case_id": r.id, "summary": svc.unpack(r.report or "{}").get("summary", "")}
                for r in previous
                if query in (r.report or "").casefold()
            ][:5]
            key = "HISTORY_" + sha256(query.encode()).hexdigest()[:8]
            rows = [
                svc.add_evidence(db, case, key, "Sự cố tương tự trong dự án", json.dumps(found))
            ]
        elif name == "read_evidence":
            rows = list(
                db.scalars(
                    select(DiagnosticEvidence).where(
                        DiagnosticEvidence.case_id == case.id,
                        DiagnosticEvidence.id.in_(args["evidence_ids"]),
                    )
                )
            )
            if len(rows) != len(set(args["evidence_ids"])):
                raise DiagnosticFailure("EVIDENCE_SCOPE_MISMATCH")
        else:
            kind = {
                "get_deployment_context": "SNAPSHOT",
                "get_apk_comparison": "SNAPSHOT",
                "get_device_observation": "DEVICE",
                "get_install_evidence": "INSTALL",
                "get_runtime_logs": "RUNTIME_LOGS",
            }[name]
            rows = list(
                db.scalars(
                    select(DiagnosticEvidence).where(
                        DiagnosticEvidence.case_id == case.id,
                        DiagnosticEvidence.kind == kind,
                    )
                )
            )
        data = []
        for row in rows:
            content = row.content
            if name == "get_device_observation":
                try:
                    observation = json.loads(content)
                    minimum = svc.unpack(case.snapshot).get("min_sdk")
                    observed_sdk = observation.get("sdk")
                    if minimum is not None and str(observed_sdk).isdigit():
                        observation["meets_min_sdk"] = int(observed_sdk) >= int(minimum)
                    content = json.dumps(observation)
                except (ValueError, TypeError, AttributeError):
                    pass
            total = len(content.splitlines())
            if name == "get_runtime_logs":
                content = "\n".join(
                    content.splitlines()[args["start_line"] : args["start_line"] + args["limit"]]
                )
            self.seen.add(row.id)
            data.append(
                {
                    "evidence_id": row.id,
                    "kind": row.kind,
                    "captured_at": row.captured_at,
                    "content": content[:12000],
                    "truncated": len(content) > 12000,
                    "total_lines": total,
                }
            )
        return {"evidence": data, "missing": not bool(data)}
