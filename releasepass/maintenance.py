"""Local maintenance gate shared by API, runner and launchers."""
import json
import os
from pathlib import Path


def active(data):
    return (Path(data) / 'full-backup-maintenance.json').exists()


def internal_resume(data):
    path = Path(data) / 'full-backup-maintenance.json'
    if not path.exists():
        return False
    return os.environ.get('RELEASEPASS_BACKUP_RESUME') == json.loads(path.read_text())['token']


def require_available(data):
    if active(data) and not internal_resume(data):
        raise RuntimeError('BACKUP_IN_PROGRESS')


def install_gate(app, data, *, runner_reports=False):
    from fastapi.responses import JSONResponse
    @app.middleware('http')
    async def maintenance_gate(request, call_next):
        allowed = request.url.path == '/health' or (runner_reports and request.url.path.startswith('/runner/jobs/'))
        if active(data) and not allowed:
            return JSONResponse(status_code=503, headers={'Retry-After': '60'},
                                content={'detail': {'code': 'BACKUP_IN_PROGRESS'}})
        return await call_next(request)
