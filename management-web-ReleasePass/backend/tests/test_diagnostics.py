import json
import os
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from time import time
from uuid import uuid4

import pytest
from pypdf import PdfReader
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from test_approvals import approval_setup, auth  # noqa: F401

from app.models.accounts import Membership, Project, Role, User
from app.models.diagnostics import DiagnosticAgentRun, DiagnosticCase, DiagnosticToolCall
from app.models.inventory import Device
from app.models.releases import Deployment, DeploymentStatus, ReleaseRequest
from app.services.accounts import passwords
from app.services.diagnostics.orchestrator import run_once
from app.services.diagnostics.redaction import redact


@pytest.fixture
def investigation(approval_setup):  # noqa: F811
    client, engine, _, _, request_id = approval_setup
    with Session(engine) as db, db.begin():
        release = db.get_one(ReleaseRequest, request_id)
        device = db.get_one(Device, release.device_id)
        job = Deployment(
            request_id=release.id,
            device_id=device.id,
            runner_id=device.runner_id,
            prepared_by=release.approver_id,
            status=DeploymentStatus.SUCCEEDED,
            prepared_at=int(time()) - 30,
            started_at=int(time()) - 20,
            finished_at=int(time()) - 10,
            reason="installed",
            installed_sha256="ab" * 32,
            observed_version_code="1",
        )
        db.add(job)
        db.flush()
        device.current_deployment_id = job.id
        project = Project(name="Other diagnostic project")
        outsider = User(username="outsider", password_hash=passwords.hash("test"))
        db.add_all([project, outsider])
        db.flush()
        db.add(Membership(project_id=project.id, user_id=outsider.id, role=Role.DEVELOPER))
        job_id = job.id
    headers = {
        name: auth(client, name, str(uuid4()))
        for name in ("admin", "developer", "approver", "outsider")
    }
    return client, engine, job_id, headers


def create(client, job, headers):
    response = client.post(
        f"/deployments/{job}/diagnostic-cases",
        headers=headers,
        json={"description": "Ứng dụng thoát khi đăng nhập"},
    )
    assert response.status_code == 202, response.text
    return response.json()


def collect(client):
    runner = {"X-Runner-Token": "test-runner", "Idempotency-Key": str(uuid4())}
    claimed = client.post("/runner/diagnostic-tasks/claim", headers=runner)
    assert claimed.status_code == 200, claimed.text
    task = claimed.json()
    assert task
    result = client.post(
        f"/runner/diagnostic-tasks/{task['id']}/finish",
        headers=runner,
        json={
            "claim_token": task["claim_token"],
            "error_code": None,
            "evidence": [
                {
                    "kind": "DEVICE",
                    "captured_at": int(time()),
                    "content": json.dumps({"sdk": "35", "package_name": task["package_name"]}),
                },
                {
                    "kind": "RUNTIME_LOGS",
                    "captured_at": int(time()),
                    "content": "NoSuchMethodError at Login. Authorization: Bearer do-not-export",
                },
            ],
        },
    )
    assert result.status_code == 200, result.text
    return task


class TestProvider:
    __test__ = False

    def respond(self, role, inputs, tools, timeout):
        assert 0 < timeout <= 40
        outputs = [i for i in inputs if i.get("type") == "function_call_output"]
        if not outputs:
            catalog = json.loads(inputs[1]["content"])["evidence_catalog"]
            if role == "APK_ENVIRONMENT":
                names = [("get_apk_comparison", {}), ("get_device_observation", {})]
            elif role == "LOG_HISTORY":
                names = [
                    ("get_install_evidence", {}),
                    ("get_runtime_logs", {"start_line": 0, "limit": 100}),
                ]
            else:
                names = [("read_evidence", {"evidence_ids": [r["id"] for r in catalog]})]
            return {
                "usage": {"input_tokens": 12, "output_tokens": 8},
                "output": [
                    {
                        "type": "function_call",
                        "call_id": str(uuid4()),
                        "name": name,
                        "arguments": json.dumps(args),
                    }
                    for name, args in names
                ],
            }
        sources = [e for output in outputs for e in json.loads(output["output"])["evidence"]]
        result = {
            "summary": "Có dấu hiệu lỗi tương thích API, cần Developer xác minh.",
            "facts": [
                {
                    "text": "Đã có dữ liệu của lần triển khai.",
                    "evidence_ids": [sources[0]["evidence_id"]],
                }
            ],
            "hypotheses": [],
            "missing": ["Chưa có mapping của bản build."],
            "recommendations": ["Kiểm tra stack trace trước khi xem xét rollback."],
        }
        return {
            "usage": {"input_tokens": 20, "output_tokens": 30},
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": json.dumps(result)}],
                },
            ],
        }


def test_three_agents_read_evidence_pdf_encryption_and_role_boundaries(investigation):
    client, engine, job, headers = investigation
    route = f"/deployments/{job}/diagnostic-cases"
    assert (
        client.post(route, headers=headers["admin"], json={"description": "test"}).status_code
        == 403
    )
    assert client.get(route, headers=headers["outsider"]).status_code == 403
    first = create(client, job, headers["developer"])
    replay = create(client, job, headers["developer"])
    assert first == replay
    collect(client)
    settings = client.app.state.settings
    assert run_once(engine, settings, TestProvider(), collection_wait=0) == first["id"]
    path = f"/diagnostic-cases/{first['id']}"
    report = client.get(path, headers=headers["developer"]).json()
    assert report["status"] == "COMPLETED", report
    assert {a["role"] for a in report["agents"]} == {"APK_ENVIRONMENT", "LOG_HISTORY", "REVIEWER"}
    assert all(a["status"] == "COMPLETED" and a["rounds"] == 2 for a in report["agents"])
    assert client.get(path, headers=headers["approver"]).status_code == 200
    assert client.get(path, headers=headers["outsider"]).status_code == 403
    assert client.get(path + "/evidence", headers=headers["outsider"]).status_code == 403
    evidence = client.get(path + "/evidence", headers=headers["developer"]).json()
    assert "do-not-export" not in json.dumps(evidence)
    pdf_path = path + f"/report.pdf?version={report['version']}"
    pdf = client.get(pdf_path, headers=headers["approver"])
    assert pdf.status_code == 200, pdf.text[:200]
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["cache-control"] == "no-store"
    generated_stamp = datetime.fromtimestamp(
        report["updated_at"], timezone(timedelta(hours=7))
    ).strftime("%d-%m-%Y_%H-%M-%S")
    assert f"_{generated_stamp}_v{report['version']}.pdf" in pdf.headers["content-disposition"]
    reader = PdfReader(BytesIO(pdf.content))
    text_content = "\n".join(page.extract_text() for page in reader.pages)
    assert "Báo cáo tổng hợp sự cố" in text_content
    assert "do-not-export" not in text_content
    import pymupdf

    document = pymupdf.open(stream=pdf.content, filetype="pdf")
    spans = [
        span
        for page in document
        for block in page.get_text("dict")["blocks"]
        if "lines" in block
        for line in block["lines"]
        for span in line["spans"]
    ]
    assert any(span["size"] == 13 for span in spans)
    if os.name == "nt":
        assert any("TimesNewRoman" in span["font"] for span in spans)
    assert client.get(pdf_path, headers=headers["outsider"]).status_code == 403
    assert (
        client.get(path + "/report.pdf?version=999", headers=headers["developer"]).status_code
        == 409
    )
    with engine.connect() as connection:
        encrypted = connection.execute(
            text("SELECT report FROM diagnostic_cases WHERE id=:id"), {"id": first["id"]}
        ).scalar_one()
        assert encrypted.startswith("rpf1:") and "Developer" not in encrypted
    with Session(engine) as db:
        assert db.get_one(Deployment, job).status == DeploymentStatus.SUCCEEDED


def test_cancel_revoked_membership_missing_key_and_collector_scope(investigation):
    client, engine, job, headers = investigation
    first = create(client, job, headers["approver"])
    path = f"/diagnostic-cases/{first['id']}"
    assert (
        client.post(
            path + "/cancel",
            headers=headers["developer"],
            json={"expected_version": first["version"]},
        ).status_code
        == 403
    )
    cancel = client.post(
        path + "/cancel", headers=headers["approver"], json={"expected_version": first["version"]}
    )
    assert cancel.status_code == 200, cancel.text
    assert cancel.json()["status"] == "CANCELLED"
    assert (
        client.get(path + "/report.pdf?version=1", headers=headers["approver"]).status_code == 409
    )
    h = {**headers["developer"], "Idempotency-Key": str(uuid4())}
    second = create(client, job, h)
    collect(client)
    assert (
        client.post(
            "/runner/diagnostic-tasks/claim",
            headers={"X-Runner-Token": "wrong-runner", "Idempotency-Key": str(uuid4())},
        ).json()
        is None
    )
    settings = client.app.state.settings
    settings.openai_api_key = None
    settings.diagnostics_api_key_file = None
    run_once(engine, settings, collection_wait=0)
    read = client.get(f"/diagnostic-cases/{second['id']}", headers=headers["developer"]).json()
    assert read["status"] == "FAILED" and read["error_code"] == "AI_NOT_CONFIGURED"
    third = create(client, job, {**h, "Idempotency-Key": str(uuid4())})
    with Session(engine) as db, db.begin():
        user = db.scalar(select(User).where(User.username == "developer"))
        db.query(Membership).filter(Membership.user_id == user.id).delete()
    run_once(engine, settings, TestProvider(), collection_wait=0)
    assert client.get(f"/diagnostic-cases/{third['id']}", headers=h).status_code == 403


def test_disallowed_model_tools_and_false_evidence_are_rejected(investigation):
    client, engine, job, headers = investigation
    first = create(client, job, headers["developer"])
    collect(client)

    class BadProvider:
        def respond(self, *args):
            return {
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "bad",
                        "name": "install_apk",
                        "arguments": "{}",
                    }
                ]
            }

    run_once(engine, client.app.state.settings, BadProvider(), collection_wait=0)
    with Session(engine) as db:
        assert db.get_one(Deployment, job).status == DeploymentStatus.SUCCEEDED
        runs = db.scalars(
            select(DiagnosticAgentRun).where(
                DiagnosticAgentRun.case_id == first["id"],
            )
        ).all()
        assert all(r.error_code == "TOOL_NOT_ALLOWED" for r in runs)


def test_secret_redaction():
    result = redact("PIN=123456\nAuthorization: Bearer hidden\nemail=test@example.test")
    assert all(value not in result for value in ("123456", "hidden", "test@example.test"))


def test_resume_expired_worker_lease_and_immutable_evidence(investigation):
    client, engine, job, headers = investigation
    case = create(client, job, headers["developer"])
    collect(client)
    with Session(engine) as db, db.begin():
        saved = db.get_one(DiagnosticCase, case["id"])
        saved.status = "ANALYZING"
        saved.lease_owner, saved.lease_until = str(uuid4()), int(time()) - 1
        old_run = DiagnosticAgentRun(
            case_id=saved.id,
            role="APK_ENVIRONMENT",
            status="RUNNING",
            model="test",
            started_at=int(time()) - 5,
            reserved_tokens=79000,
        )
        db.add(old_run)
        db.flush()
        old_id = old_run.id
    run_once(engine, client.app.state.settings, TestProvider(), collection_wait=0)
    with Session(engine) as db:
        old = db.get_one(DiagnosticAgentRun, old_id)
        assert old.error_code == "WORKER_RESTARTED" and old.reserved_tokens == 0
        assert db.get_one(DiagnosticCase, case["id"]).status == "COMPLETED"
    path = f"/diagnostic-cases/{case['id']}"
    page = client.get(path + "/evidence?limit=1", headers=headers["developer"]).json()
    assert len(page["items"]) == 1 and page["total"] >= 4
    source = page["items"][0]
    assert (
        client.get(path + "/evidence/" + source["id"], headers=headers["developer"]).json()
        == source
    )
    assert (
        client.get(path + "/evidence/" + str(uuid4()), headers=headers["developer"]).status_code
        == 404
    )
    assert client.get(path + "/evidence?limit=11", headers=headers["developer"]).status_code == 422


def test_cancellation_during_provider_call_does_not_publish_result(investigation):
    client, engine, job, headers = investigation
    first = create(client, job, headers["developer"])
    collect(client)

    class CancellingProvider(TestProvider):
        def respond(self, role, inputs, tools, timeout):
            if role == "APK_ENVIRONMENT":
                path = f"/diagnostic-cases/{first['id']}"
                current = client.get(path, headers=headers["developer"]).json()
                result = client.post(
                    path + "/cancel",
                    headers={**headers["developer"], "Idempotency-Key": str(uuid4())},
                    json={"expected_version": current["version"]},
                )
                assert result.status_code == 200
            return super().respond(role, inputs, tools, timeout)

    run_once(engine, client.app.state.settings, CancellingProvider(), collection_wait=0)
    with Session(engine) as db:
        saved = db.get_one(DiagnosticCase, first["id"])
        assert saved.status == "CANCELLED" and saved.report is None
        assert db.get_one(Deployment, job).status == DeploymentStatus.SUCCEEDED


@pytest.mark.parametrize("mode", ["false_reference", "budget"])
def test_false_citations_and_token_budget_cannot_create_valid_report(investigation, mode):
    client, engine, job, headers = investigation
    first = create(client, job, headers["developer"])
    collect(client)

    class FalseCitationProvider(TestProvider):
        def respond(self, *args):
            response = super().respond(*args)
            for output in response["output"]:
                if output["type"] == "message":
                    result = json.loads(output["content"][0]["text"])
                    result["facts"][0]["evidence_ids"] = [str(uuid4())]
                    output["content"][0]["text"] = json.dumps(result)
            return response

    settings = client.app.state.settings
    if mode == "budget":
        settings.diagnostics_max_tokens = 1000
    run_once(engine, settings, FalseCitationProvider(), collection_wait=0)
    with Session(engine) as db:
        row = db.get_one(DiagnosticCase, first["id"])
        assert row.status == "FAILED"
        errors = list(
            db.scalars(
                select(DiagnosticAgentRun.error_code).where(DiagnosticAgentRun.case_id == row.id)
            )
        )
        expected = (
            "EVIDENCE_REFERENCE_INVALID" if mode == "false_reference" else "TOKEN_BUDGET_EXHAUSTED"
        )
        assert errors and all(e == expected for e in errors)
        if mode == "budget":
            assert not db.scalar(
                select(DiagnosticToolCall.id).where(DiagnosticToolCall.case_id == row.id)
            )


@pytest.mark.skipif(
    os.environ.get("LIVE_DIAGNOSTICS_TEST") != "1",
    reason="Explicit opt-in; uses configured 9Router model",
)
def test_live_three_agents_through_9router(investigation):
    client, engine, job, headers = investigation
    first = create(client, job, headers["developer"])
    collect(client)
    settings = client.app.state.settings
    assert settings.diagnostic_key(), "Configure the local gateway key first"
    assert settings.diagnostics_model == "cx/gpt-6.1-sol"
    run_once(engine, settings, collection_wait=0)
    path = f"/diagnostic-cases/{first['id']}"
    report = client.get(path, headers=headers["developer"]).json()
    assert report["status"] in ("COMPLETED", "PARTIAL"), report["error_code"]
    assert len(report["agents"]) == 3
    assert all(a["status"] == "COMPLETED" for a in report["agents"]), report["agents"]
    assert report["report"]["facts"]
    pdf = client.get(
        path + f"/report.pdf?version={report['version']}", headers=headers["developer"]
    )
    assert pdf.status_code == 200
    target = Path(__file__).resolve().parents[2] / ".runtime/diagnostics/live-smoke.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(pdf.content)
