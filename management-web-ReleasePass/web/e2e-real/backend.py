"""Start an isolated ReleasePass backend or invoke the actual dev simulators."""
import json
import os
import re
import shutil
import sys
from pathlib import Path
from secrets import token_hex
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.cli import seed_dev
from app.config import Settings

PASSWORD = "releasepass-playwright"


def target():
    identifier = os.environ["RELEASEPASS_TEST_RUN"]
    if not re.fullmatch(r"[0-9a-f]{32}", identifier):
        raise ValueError("Invalid test run identifier.")
    schema = "playwright_" + identifier
    storage = ROOT / "backend" / "storage" / schema
    url = make_url(Settings().test_database_url)
    if url.database != "releasepass_test" or url.drivername != "postgresql+psycopg":
        raise ValueError("Playwright requires TEST_DATABASE_URL for releasepass_test.")
    return schema, storage, url


def serve():
    import uvicorn

    from app.main import create_app

    schema, storage, url = target()
    admin = create_engine(url, hide_parameters=True)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    admin.dispose()
    isolated = url.update_query_dict({"options": f"-csearch_path={schema}"})
    engine = create_engine(isolated, hide_parameters=True)
    storage.mkdir(parents=True)
    settings = Settings(
        database_url=isolated.render_as_string(hide_password=False),
        app_env="dev", audit_key=SecretStr(token_hex(32)), apk_storage_dir=storage / "apk",
        dev_seed_password=SecretStr(PASSWORD),
    )
    with engine.connect() as conn:
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    with Session(engine) as db, db.begin():
        seed_dev(db, settings)
    engine.dispose()
    uvicorn.run(create_app(settings), host="127.0.0.1", port=8000, access_log=False)


def simulate():
    import httpx

    import tools.card_sim.__main__ as card_sim
    import tools.runner_sim.__main__ as runner_sim

    _, storage, _ = target()
    card_sim.CARDS = storage / "cards"
    runner_sim.RUNNER_STATE = storage / "runner"
    data = json.load(sys.stdin)
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30) as client:
        login = card_sim.call(client, "POST", "/auth/login", {
            "username": data["username"], "password": PASSWORD,
        })
        client.headers["Authorization"] = "Bearer " + login["token"]
        action = data["action"]
        if action == "enroll":
            result = card_sim.enroll(client, SimpleNamespace(owner_id=data["owner_id"]))
        elif action == "sign":
            card_sim.claim_grant(client, data["grant_id"], confirm=False)
            path = f"/release-requests/{data['request_id']}"
            comparison = card_sim.call(client, "GET", f"{path}/comparison")
            challenge = card_sim.call(client, "POST", f"{data.get('prefix', '')}{path}/signing-challenges", {
                "revision": data["revision"], "card_id": data["card_id"],
                "comparison_ack": True, "comparison_version": comparison["comparison_version"],
            })
            result = card_sim.sign_challenge(client, challenge, confirm=False)
        elif action == "run":
            result = runner_sim.run_job(client, data["deployment_id"], data["runner_token"], login["token"])
        else:
            raise ValueError("Unsupported simulator action.")
    print(json.dumps(result))


def cleanup():
    schema, storage, url = target()
    engine = create_engine(url, hide_parameters=True)
    with engine.begin() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
    engine.dispose()
    if storage.exists():
        resolved = storage.resolve()
        parent = (ROOT / 'backend' / 'storage').resolve()
        if storage.is_symlink() or resolved.parent != parent or not resolved.is_relative_to(ROOT.resolve()):
            raise ValueError('Test storage must stay within the repository.')
        shutil.rmtree(resolved)


if __name__ == "__main__":
    {"serve": serve, "simulate": simulate, "cleanup": cleanup}[sys.argv[1]]()
