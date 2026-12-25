import io
import json
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models.accounts import Membership, Project, Role, User
from app.models.notifications import Notification
from app.services import ci_builds
from app.services.accounts import passwords

FIXTURES = Path(__file__).parent / "fixtures" / "apk"
REPO = "acme/app"


def zipped(name: str) -> bytes:
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("app-release.apk", (FIXTURES / name).read_bytes())
    return buffer.getvalue()


def run(run_id: int, actor: str) -> dict:
    return {
        "id": run_id,
        "run_number": run_id - 100,
        "head_sha": f"{run_id:040x}",
        "head_branch": "main",
        "html_url": f"https://github.com/{REPO}/actions/runs/{run_id}",
        "updated_at": "2026-12-24T10:00:00Z",
        "actor": {"login": actor},
        "head_commit": {"message": f"Build {run_id}\n\nbody"},
    }


class FakeGitHub:
    """Runs 101/102 build valid APKs, 103 is signed with another key, 104 has no artifact."""

    def __init__(self) -> None:
        self.runs = [
            run(101, "OctoCat"),
            run(102, "stranger"),
            run(103, "octocat"),
            run(104, "octocat"),
        ]
        self.apks = {101: "app-v1.apk", 102: "app-v2.apk", 103: "app-otherkey.apk"}
        self.blob_auth: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.url.host == "blob.example":
            self.blob_auth.append(request.headers.get("Authorization"))
            return httpx.Response(200, content=zipped(self.apks[int(path.strip("/"))]))
        assert request.headers["Authorization"] == "Bearer " + "t" * 40
        if path == f"/repos/{REPO}/actions/runs":
            assert request.url.params["status"] == "success"
            return httpx.Response(200, json={"workflow_runs": self.runs})
        if path.endswith("/artifacts"):
            run_id = int(path.split("/")[-2])
            items = (
                []
                if run_id == 104
                else [
                    {
                        "name": "releasepass-apk",
                        "expired": False,
                        "archive_download_url": f"https://api.github.com/x/{run_id}/zip",
                    }
                ]
            )
            return httpx.Response(200, json={"artifacts": items})
        if path.endswith("/zip"):
            run_id = path.split("/")[-2]
            return httpx.Response(302, headers={"Location": f"https://blob.example/{run_id}"})
        return httpx.Response(404)


def test_github_builds_are_pulled_with_provenance(
    database: tuple[Settings, Engine], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, engine = database
    apk = json.loads((FIXTURES / "fixtures.json").read_text())[0]
    settings.apk_storage_dir = tmp_path
    github = FakeGitHub()
    original = ci_builds._client
    monkeypatch.setattr(
        ci_builds, "_client", lambda source, _: original(source, httpx.MockTransport(github))
    )
    with Session(engine, expire_on_commit=False) as db, db.begin():
        hashed = passwords.hash("ci-test")
        project = Project(name="CI")
        admin = User(username="admin", password_hash=hashed, is_admin=True)
        developer = User(username="developer", password_hash=hashed)
        other = User(username="other", password_hash=hashed)
        outsider = User(username="outsider", password_hash=hashed)
        db.add_all([project, admin, developer, other, outsider])
        db.flush()
        db.add_all(
            [
                Membership(project_id=project.id, user_id=developer.id, role=Role.DEVELOPER),
                Membership(project_id=project.id, user_id=other.id, role=Role.DEVELOPER),
            ]
        )
    with TestClient(create_app(settings)) as client:

        def auth(username: str) -> dict[str, str]:
            body = {"username": username, "password": "ci-test"}
            return {
                "Authorization": f"Bearer {client.post('/auth/login', json=body).json()['token']}"
            }

        admin_h, dev_h, other_h = auth("admin"), auth("developer"), auth("other")
        base = f"/projects/{project.id}"
        policy = {key: apk[key] for key in ("package_name", "certificate_sha256")}
        assert client.put(f"{base}/apk-policy", headers=admin_h, json=policy).status_code == 200

        outsider = auth("outsider")
        assert client.get(f"{base}/ci", headers=outsider).status_code == 403
        assert client.put(f"{base}/ci", headers=dev_h, json={"repository": REPO}).status_code == 422
        bad = {"repository": "bad repo", "token": "t" * 40}
        assert client.put(f"{base}/ci", headers=dev_h, json=bad).status_code == 422
        # The Developer connects the repository; an Admin has no part in it.
        setup = client.put(
            f"{base}/ci", headers=dev_h, json={"repository": REPO, "token": "t" * 40}
        )
        assert setup.status_code == 200 and "token" not in setup.text
        assert client.get(f"{base}/ci", headers=admin_h).status_code == 403
        assert client.post(f"{base}/ci/sync", headers=outsider).status_code == 403

        # Each Developer links their own GitHub account; the first claim wins.
        bad_login = client.put(f"{base}/ci/me", headers=dev_h, json={"github_login": "-x"})
        assert bad_login.status_code == 422
        linked = client.put(f"{base}/ci/me", headers=dev_h, json={"github_login": "OctoCat"})
        assert linked.json()["identities"] == [
            {"github_login": "octocat", "user_id": developer.id, "username": "developer"}
        ]
        stolen = client.put(f"{base}/ci/me", headers=other_h, json={"github_login": "octocat"})
        assert stolen.status_code == 409
        assert len(client.delete(f"{base}/ci/me", headers=other_h).json()["identities"]) == 1

        builds = client.post(f"{base}/ci/sync", headers=dev_h).json()["builds"]
        by_run = {row["run_id"]: row for row in builds}
        assert by_run[101]["status"] == "IMPORTED" and by_run[101]["developer_id"] == developer.id
        assert by_run[101]["commit_message"] == "Build 101"
        assert by_run[102]["status"] == "REJECTED" and "stranger" in by_run[102]["reason"]
        assert by_run[103]["status"] == "REJECTED" and "chính sách" in by_run[103]["reason"]
        assert by_run[104]["status"] == "REJECTED" and "releasepass-apk" in by_run[104]["reason"]
        assert github.blob_auth and set(github.blob_auth) == {None}  # token never leaves GitHub

        artifacts = client.get(f"{base}/artifacts", headers=dev_h).json()
        assert [row["sha256"] for row in artifacts] == [apk["sha256"]]
        ci = artifacts[0]["ci"]
        assert ci["commit_sha"] == f"{101:040x}" and ci["repository"] == REPO
        assert ci["run_url"].endswith("/runs/101") and ci["actor"] == "OctoCat"
        assert artifacts[0]["uploaded_by"] == developer.id
        assert sorted(p.name for p in tmp_path.iterdir()) == [apk["sha256"] + ".apk"]

        # The other Developer links "stranger" and syncs: the rejected run is retried.
        client.put(f"{base}/ci/me", headers=other_h, json={"github_login": "stranger"})
        again = {
            row["run_id"]: row
            for row in client.post(f"{base}/ci/sync", headers=other_h).json()["builds"]
        }
        assert again[102]["status"] == "IMPORTED" and again[102]["developer_id"] == other.id
        downloads = len(github.blob_auth)
        client.post(f"{base}/ci/sync", headers=dev_h)
        assert len(github.blob_auth) == downloads + 1  # only 103 (rejected) is fetched again

    with Session(engine) as db:
        notes = db.scalars(select(Notification)).all()  # titles are encrypted: compare in Python
        built = sorted(n.user_id for n in notes if n.title == "Bản build mới từ GitHub")
        assert built == sorted([developer.id, other.id])
        assert all(n.user_id != admin.id for n in notes)


def test_github_errors_are_reported_and_retried(
    database: tuple[Settings, Engine], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, engine = database
    original = ci_builds._client
    denied = httpx.MockTransport(lambda request: httpx.Response(401))
    monkeypatch.setattr(ci_builds, "_client", lambda source, _: original(source, denied))
    with Session(engine, expire_on_commit=False) as db, db.begin():
        project = Project(name="CI errors")
        db.add(project)
        db.flush()
        from app.models.ci import CiSource

        db.add(
            CiSource(
                project_id=project.id,
                repository=REPO,
                artifact_name="releasepass-apk",
                token="t" * 40,
                connected_at=0,
            )
        )
    with Session(engine) as db, db.begin():
        assert ci_builds.sync_project(db, settings, project.id, None) == 0  # type: ignore[arg-type]
        source = db.get(CiSource, project.id)
        assert source is not None and "token" in (source.last_error or "")
