"""Opt-in browser + real HTTP + collector + real 9Router, in an isolated DB schema."""

import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
import pytest
import uvicorn
from test_diagnostics import (
    TestProvider,
    approval_setup,  # noqa: F401
    investigation,  # noqa: F401
)

from app.main import create_app
from app.services.diagnostics.orchestrator import run_once

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    os.environ.get("LIVE_DIAGNOSTICS_BROWSER") != "1", reason="Opt-in browser and real 9Router"
)
def test_browser_worker_collector_pdf_end_to_end(investigation, tmp_path):  # noqa: F811
    client, engine, job, _ = investigation
    settings = client.app.state.settings
    settings.browser_session_origins = ["http://127.0.0.1:5183"]
    settings.oracle_enabled = False
    for port in (18101, 5183):
        with socket.socket() as probe:
            assert probe.connect_ex(("127.0.0.1", port)) != 0, (
                "Test port occupied; no process stopped"
            )
    observed_http = []
    application = create_app(settings)

    @application.middleware("http")
    async def observe_pdf(request, call_next):
        response = await call_next(request)
        if "/report" in request.url.path:
            observed_http.append(
                {
                    "method": request.method,
                    "status": response.status_code,
                    "bytes": response.headers.get("content-length"),
                    "agent": request.headers.get("user-agent", "")[:100],
                }
            )
        return response

    server = uvicorn.Server(
        uvicorn.Config(application, host="127.0.0.1", port=18101, log_level="warning")
    )
    http_thread = threading.Thread(target=server.run, daemon=True)
    stop = threading.Event()
    errors = []

    def work():
        while not stop.is_set():
            try:
                provider = (
                    TestProvider() if os.environ.get("DEBUG_DIAGNOSTICS_PROVIDER") == "1" else None
                )
                run_once(engine, settings, provider)
            except Exception as exc:
                errors.append(type(exc).__name__)
                return
            stop.wait(0.2)

    worker = threading.Thread(target=work, daemon=True)
    processes = []
    logs = []
    try:
        http_thread.start()
        worker.start()
        env = dict(os.environ)
        env["VITE_BACKEND_PROXY"] = "http://127.0.0.1:18101"
        env["VITE_API_MODE"] = "real"
        node = Path("D:/DevTools/nodejs/node.exe")
        runner_config = tmp_path / "runner.json"
        runner_config.write_text(json.dumps({"token": "test-runner"}))
        command_sets = [
            (
                [
                    str(node),
                    str(ROOT / "web/node_modules/vite/bin/vite.js"),
                    "--mode",
                    "real",
                    "--port",
                    "5183",
                    "--strictPort",
                ],
                ROOT / "web",
            ),
            (
                [
                    str(ROOT / "backend/.venv/Scripts/python.exe"),
                    "-m",
                    "tools.diagnostic_collector",
                    "--backend",
                    "http://127.0.0.1:18101",
                    "--runner-config",
                    str(runner_config),
                ],
                ROOT,
            ),
        ]
        for index, (command, cwd) in enumerate(command_sets):
            log = (tmp_path / f"process-{index}.log").open("wb")
            logs.append(log)
            processes.append(
                subprocess.Popen(
                    command,
                    cwd=cwd,
                    env=env,
                    stdout=log,
                    stderr=log,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            )
        for url in ("http://127.0.0.1:18101/health", "http://127.0.0.1:5183"):
            deadline = time.monotonic() + 40
            while True:
                try:
                    if httpx.get(url, timeout=2, trust_env=False).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                assert time.monotonic() < deadline, "Isolated HTTP service did not start"
                time.sleep(0.2)
        configuration = tmp_path / "browser.json"
        configuration.write_text(
            json.dumps(
                {
                    "backend": "http://127.0.0.1:18101",
                    "web": "http://127.0.0.1:5183",
                    "credentials": {"developer": {"password": "test"}},
                    "deployment_id": job,
                }
            )
        )
        env["DIAGNOSTIC_LIVE_CONFIG"] = str(configuration)
        env["LIVE_ROLE"] = "developer"
        result = subprocess.run(
            [str(node), str(ROOT / "tools/test_diagnostic_live.cjs")],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=240,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            (ROOT / ".runtime/diagnostics/http-debug.json").write_text(json.dumps(observed_http))
        assert result.returncode == 0, result.stderr[-1500:]
        assert not errors
        assert (ROOT / ".runtime/diagnostics/live-web.pdf").is_file()
    finally:
        stop.set()
        for process in processes:
            process.terminate()
            process.wait(timeout=10)
        for log in logs:
            log.close()
        worker.join(timeout=45)
        server.should_exit = True
        http_thread.join(timeout=10)
