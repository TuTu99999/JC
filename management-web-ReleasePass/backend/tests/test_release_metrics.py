from app.services.release_metrics import WEEK, Event, Finished, compute, week_start

# Monday 2026-12-21 00:00 Vietnam time (= 2026-12-20 17:00 UTC).
MONDAY = 1_797_786_000
HOUR = 3600


def test_week_starts_on_monday_in_vietnam_time() -> None:
    assert week_start(MONDAY) == MONDAY
    assert week_start(MONDAY + 6 * 86400 + 23 * HOUR) == MONDAY
    assert week_start(MONDAY - 1) == MONDAY - WEEK  # Sunday 23:59:59 belongs to last week


def test_dora_metrics_per_week() -> None:
    now = MONDAY + 2 * 86400
    last = MONDAY - WEEK
    deployments = [
        Finished("phone-a", "SUCCEEDED", last + HOUR),
        Finished("phone-a", "FAILED", last + 10 * HOUR),
        Finished("phone-a", "SUCCEEDED", last + 13 * HOUR),  # restored 3 h later
        Finished("phone-b", "UNKNOWN", MONDAY + HOUR),  # never restored
        Finished("phone-b", "SUCCEEDED", MONDAY - 30 * WEEK),  # outside the window
    ]
    events = [
        Event("r1", "PENDING_APPROVAL", last), Event("r1", "APPROVED", last + 2 * HOUR),
        Event("r2", "PENDING_APPROVAL", last), Event("r2", "PARTIALLY_APPROVED", last + HOUR),
        Event("r2", "APPROVED", last + 6 * HOUR),
        Event("r3", "PENDING_APPROVAL", last), Event("r3", "REJECTED", last + HOUR),
        Event("r3", "APPROVED", MONDAY),  # no open round: ignored
    ]
    result = compute(deployments, events, now, 4)
    weeks = result["weeks"]
    assert [row["start"] for row in weeks] == [MONDAY - 3 * WEEK, MONDAY - 2 * WEEK, last, MONDAY]
    assert weeks[2] | {} == {
        "start": last, "deployments": 2, "failed": 1, "failure_rate": 1 / 3,
        "approvals": 2, "approval_wait_median": 4 * HOUR,
        "recoveries": 1, "recovery_median": 3 * HOUR,
    }
    assert weeks[3]["failed"] == 1 and weeks[3]["failure_rate"] == 1.0
    assert weeks[0]["failure_rate"] is None and weeks[0]["approval_wait_median"] is None
    summary = result["summary"]
    assert summary["deployments"] == 2 and summary["per_week"] == 0.5
    assert summary["failure_rate"] == 2 / 4
    assert summary["unrecovered"] == 1
    assert summary["recovery_median"] == 3 * HOUR


def test_release_metrics_http(database, tmp_path) -> None:
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from app.main import create_app
    from app.models.accounts import Membership, Project, Role, User
    from app.services.accounts import passwords

    settings, engine = database
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash("metrics-test")
        project = Project(name="Metrics")
        approver = User(username="approver", password_hash=hashed)
        outsider = User(username="outsider", password_hash=hashed)
        db.add_all([project, approver, outsider])
        db.flush()
        db.add(Membership(project_id=project.id, user_id=approver.id, role=Role.APPROVER))
    with TestClient(create_app(settings)) as client:

        def auth(username: str) -> dict[str, str]:
            body = {"username": username, "password": "metrics-test"}
            token = client.post("/auth/login", json=body).json()["token"]
            return {"Authorization": f"Bearer {token}"}

        path = f"/projects/{project.id}/release-metrics"
        assert client.get(path, headers=auth("outsider")).status_code == 403
        assert client.get(path + "?weeks=3", headers=auth("approver")).status_code == 422
        body = client.get(path, headers=auth("approver")).json()
        assert len(body["weeks"]) == 12
        assert body["summary"]["deployments"] == 0 and body["summary"]["failure_rate"] is None
