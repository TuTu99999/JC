"""Start the local Oracle card, backend and bridge from one terminal command."""
import json
import socket
import subprocess
import sys
import time

import httpx

from .bootstrap import bootstrap
from .oracle_runtime import ROOT, start_background
from .postgres_runtime import ensure_configured


def main():
    migrated = ROOT / 'management-web-ReleasePass/.runtime/cutover.json'
    if migrated.exists():
        subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                        str(ROOT / 'management-web-ReleasePass/scripts/start-oracle-demo.ps1')],
                       cwd=ROOT / 'management-web-ReleasePass', check=True)
        return
    from .maintenance import require_available
    require_available(ROOT / 'data')
    ensure_configured(ROOT / 'data')
    print(json.dumps(bootstrap(ROOT / 'data')))
    from .database_backup import catch_up
    catch_up(ROOT / 'data')
    print(json.dumps(start_background(create=True)))
    for name, port in [('backend', 8000), ('bridge', 8765)]:
        with socket.socket() as probe:
            probe.settimeout(1)
            listening = probe.connect_ex(('127.0.0.1', port)) == 0
        if listening:
            print(f'{name} is already listening on port {port}.')
            continue
        stdout_path = ROOT / 'data' / f'{name}.stdout.log'
        stderr_path = ROOT / 'data' / f'{name}.stderr.log'
        with stdout_path.open('wb') as stdout, stderr_path.open('wb') as stderr:
            process = subprocess.Popen(
                [sys.executable, '-m', 'releasepass.serve', name], cwd=ROOT,
                stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        with httpx.Client(timeout=1, trust_env=False) as client:
            for attempt in range(40):
                if process.poll() is not None:
                    raise RuntimeError(f'{name} stopped during startup. Inspect {stderr_path}.')
                try:
                    response = client.get(f'http://127.0.0.1:{port}/health')
                    if response.status_code == 200 and response.json().get('status') == 'ok':
                        break
                except (httpx.HTTPError, ValueError):
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError(f'{name} did not become ready. Inspect {stderr_path}.')
        print(f'{name} launched with PID {process.pid}.')


if __name__ == '__main__':
    main()
