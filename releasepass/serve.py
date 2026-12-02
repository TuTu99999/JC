import argparse
import os
from pathlib import Path
import uvicorn
import json
import threading

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('service',choices=['backend','bridge']);parser.add_argument('--port',type=int)
    args=parser.parse_args()
    migration = Path(__file__).resolve().parents[1] / 'management-web-ReleasePass/.runtime/cutover.json'
    if migration.exists():
        raise SystemExit('ReleasePass has migrated. Run: python -m releasepass.dev')
    data=Path(os.environ.get('RELEASEPASS_DATA','data'));data.mkdir(parents=True,exist_ok=True)
    from .maintenance import require_available, internal_resume
    require_available(data)
    if args.service == 'backend':
        from .postgres_runtime import ensure_configured
        ensure_configured(data)
        from .database_backup import catch_up
        if not internal_resume(data):
            catch_up(data)
    (data/f'{args.service}.pid').write_text(str(os.getpid()))
    target='releasepass.backend:create_app' if args.service=='backend' else 'releasepass.bridge:create_bridge'
    server=uvicorn.Server(uvicorn.Config(target,factory=True,host='127.0.0.1',
        port=args.port or (8000 if args.service=='backend' else 8765),workers=1,
        timeout_graceful_shutdown=300))
    stop_request=data/f'{args.service}.stop.request'
    stop_request.unlink(missing_ok=True)
    metadata=data/f'{args.service}.service.json'
    metadata.write_text(json.dumps({'pid':os.getpid(),'graceful_stop':True}))
    finished=threading.Event()
    def watch_stop():
        while not finished.wait(.25):
            if stop_request.exists():
                server.should_exit=True
                return
    threading.Thread(target=watch_stop,daemon=True).start()
    try:server.run()
    finally:
        finished.set()
        stop_request.unlink(missing_ok=True)
        metadata.unlink(missing_ok=True)
