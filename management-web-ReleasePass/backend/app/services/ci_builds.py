"""Pull signed APKs built by GitHub Actions into the project's APK store.

ReleasePass calls GitHub; GitHub never calls ReleasePass. Commit, branch and actor are
read from GitHub's API with the project's read-only token, so a CI job cannot forge
them. An imported APK is only an artifact: the Developer still signs the release with
their card before any Approver sees it.
"""

from datetime import UTC, datetime
from hashlib import sha256
from logging import getLogger
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
from typing import Any
from zipfile import BadZipFile, ZipFile

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.errors import ApiError
from app.models.accounts import Membership, Role
from app.models.ci import CiBuild, CiIdentity, CiSource
from app.services.apk import ApkInspector
from app.services.audit import record_audit
from app.services.notifications import notify

logger = getLogger(__name__)
API = "https://api.github.com"
IMPORTED, REJECTED = "IMPORTED", "REJECTED"


class SyncError(Exception):
    """GitHub could not be read; nothing is recorded and the next sync retries."""


def _client(source: CiSource, transport: httpx.BaseTransport | None) -> httpx.Client:
    return httpx.Client(
        base_url=API,
        transport=transport,
        timeout=30,
        follow_redirects=True,  # httpx drops Authorization on the cross-host artifact redirect
        headers={
            "Authorization": f"Bearer {source.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )


def _get(client: httpx.Client, url: str, **params: Any) -> Any:
    try:
        response = client.get(url, params=params or None)
    except httpx.HTTPError as exc:
        raise SyncError("Không kết nối được GitHub.") from exc
    if response.status_code in (401, 403):
        raise SyncError("GitHub từ chối token. Kiểm tra token còn hạn và có quyền Actions: read.")
    if response.status_code == 404:
        raise SyncError("Không tìm thấy repo trên GitHub, hoặc token không có quyền đọc repo.")
    if response.status_code >= 400:
        raise SyncError(f"GitHub trả lỗi {response.status_code}.")
    return response.json()


def _epoch(value: str) -> int:
    return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())


def _download_apk(
    client: httpx.Client, url: str, folder: Path, limit: int
) -> tuple[Path, str, int]:
    """Download the artifact zip and keep its single .apk, bounded by the upload limit."""
    with NamedTemporaryFile(dir=folder, suffix=".ci.zip", delete=False) as archive:
        zip_path = Path(archive.name)
        try:
            with client.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise SyncError(f"Tải artifact thất bại ({response.status_code}).")
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > limit:
                        raise ValueError("Artifact vượt giới hạn dung lượng APK.")
                    archive.write(chunk)
        except httpx.HTTPError as exc:
            zip_path.unlink(missing_ok=True)
            raise SyncError("Không tải được artifact từ GitHub.") from exc
        except BaseException:
            zip_path.unlink(missing_ok=True)
            raise
    try:
        with ZipFile(zip_path) as bundle:
            apks = [item for item in bundle.infolist() if item.filename.lower().endswith(".apk")]
            if len(apks) != 1:
                raise ValueError("Artifact phải chứa đúng một tệp .apk.")
            if apks[0].file_size > limit:
                raise ValueError("APK vượt giới hạn dung lượng.")
            with (
                bundle.open(apks[0]) as source,
                NamedTemporaryFile(dir=folder, suffix=".upload", delete=False) as target,
            ):
                apk_path = Path(target.name)
                digest = sha256()
                size = 0
                while chunk := source.read(1 << 20):
                    size += len(chunk)
                    if size > limit:  # the zip header may lie about the size
                        raise ValueError("APK vượt giới hạn dung lượng.")
                    digest.update(chunk)
                    target.write(chunk)
        return apk_path, digest.hexdigest(), size
    except BadZipFile as exc:
        raise ValueError("Artifact không phải tệp zip hợp lệ.") from exc
    finally:
        zip_path.unlink(missing_ok=True)


def _developer(db: Session, project_id: str, login: str) -> str | None:
    return db.scalar(
        select(CiIdentity.user_id)
        .join(
            Membership,
            (Membership.user_id == CiIdentity.user_id)
            & (Membership.project_id == CiIdentity.project_id),
        )
        .where(
            CiIdentity.project_id == project_id,
            CiIdentity.github_login == login.lower(),
            Membership.role == Role.DEVELOPER,
        )
    )


def _import_run(
    db: Session,
    settings: Settings,
    source: CiSource,
    client: httpx.Client,
    run: dict[str, Any],
    inspector: ApkInspector,
) -> CiBuild:
    from app.routers.inventory import register_artifact

    actor = (run.get("triggering_actor") or run.get("actor") or {}).get("login", "")
    commit = run.get("head_commit") or {}
    build = CiBuild(
        run_id=run["id"],
        project_id=source.project_id,
        status=REJECTED,
        run_number=run.get("run_number", 0),
        run_url=run["html_url"],
        repository=source.repository,
        commit_sha=run["head_sha"],
        branch=run.get("head_branch"),
        actor=actor,
        commit_message=(commit.get("message") or "").split("\n")[0][:300] or None,
        built_at=_epoch(run["updated_at"]),
        imported_at=int(time()),
    )
    developer = _developer(db, source.project_id, actor)
    if developer is None:
        build.reason = f"Tài khoản GitHub {actor} chưa được gắn với Developer nào của dự án."
        return build
    build.developer_id = developer
    artifacts = _get(client, f"/repos/{source.repository}/actions/runs/{run['id']}/artifacts")
    match = [
        item
        for item in artifacts.get("artifacts", [])
        if item["name"] == source.artifact_name and not item.get("expired")
    ]
    if not match:
        build.reason = f"Lần chạy không có artifact tên {source.artifact_name}."
        return build
    folder = settings.apk_storage_dir
    folder.mkdir(parents=True, exist_ok=True)
    path: Path | None = None
    try:
        path, digest, size = _download_apk(
            client, match[0]["archive_download_url"], folder, settings.max_apk_bytes
        )
        metadata = inspector.inspect(path)
        artifact, created = register_artifact(
            db, developer, source.project_id, path, digest, size, metadata
        )
    except ValueError as exc:
        build.reason = str(exc)
        return build
    except ApiError as exc:
        build.reason = {
            "APK_POLICY_MISMATCH": "APK không khớp chính sách APK (package/chứng chỉ ký).",
            "VALIDATION_ERROR": "Không đọc được APK: cần APK hoàn chỉnh, ký bằng một chứng chỉ.",
        }.get(exc.body.code, exc.body.message)
        return build
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
    build.status, build.artifact_id = IMPORTED, artifact.id
    if created:
        record_audit(
            db,
            settings.audit_key_bytes,
            actor=developer,
            action="artifact.ci_import",
            entity_type="artifact",
            entity_id=artifact.id,
            project_id=source.project_id,
            correlation_id=f"github-run-{run['id']}",
            payload={
                "sha256": artifact.sha256,
                "run_url": build.run_url,
                "commit": build.commit_sha,
                "github_actor": actor,
            },
        )
    notify(
        db,
        developer,
        "Bản build mới từ GitHub",
        f"{artifact.package_name} {artifact.version_name} · commit {build.commit_sha[:7]}",
        f"/projects/{source.project_id}/artifacts",
    )
    return build


def sync_project(
    db: Session,
    settings: Settings,
    project_id: str,
    inspector: ApkInspector,
    *,
    retry_rejected: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> int:
    """Import new successful runs; return how many were recorded. Caller commits."""
    source = db.get(CiSource, project_id, with_for_update=True)
    if source is None:
        return 0
    source.last_sync_at = int(time())
    recorded = 0
    try:
        with _client(source, transport) as client:
            since = datetime.fromtimestamp(source.connected_at, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            runs = _get(
                client,
                f"/repos/{source.repository}/actions/runs",
                status="success",
                per_page=20,
                created=f">={since}",
            ).get("workflow_runs", [])
            for run in sorted(runs, key=lambda item: item["id"]):
                existing = db.get(CiBuild, run["id"])
                if existing is not None and not (retry_rejected and existing.status == REJECTED):
                    continue
                if existing is not None:
                    db.delete(existing)
                    db.flush()
                db.add(_import_run(db, settings, source, client, run, inspector))
                db.flush()
                recorded += 1
        source.last_error = None
    except SyncError as exc:
        source.last_error = str(exc)[:300]
    return recorded
