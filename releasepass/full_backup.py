"""Quiesced, encrypted whole-environment backup run by Windows Task Scheduler."""
import argparse
from contextlib import ExitStack
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile

import httpx
import psycopg
from psycopg.conninfo import make_conninfo
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from . import database_backup as dbbackup
from .database_crypto import DatabaseCipher, load_secret

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
MAGIC = b'RPSYS1\x00'
AAD = b'ReleasePass/full-backup/v1'
NAME = re.compile(r'rpsys-\d{8}T\d{12}-[a-f0-9]{12}\.rpsys')
BUCKETS = {'daily': 7, 'weekly': 4, 'prechange': 7}
TASK_NAME = 'ReleasePass-Full-Backup-21h'


def command(arguments, **kwargs):
    # pg_ctl launches a persistent Windows process; inherited capture pipes can
    # remain open after pg_ctl exits. Its diagnostics already go to the log file.
    streams = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL} if Path(arguments[0]).name == 'pg_ctl.exe' else {'capture_output': True}
    result = subprocess.run([str(x) for x in arguments], **streams,
                            timeout=kwargs.pop('timeout', 90),
                            creationflags=subprocess.CREATE_NO_WINDOW, **kwargs)
    if result.returncode:
        raise RuntimeError('FULL_BACKUP_COMMAND_FAILED: ' + Path(arguments[0]).name)
    return result.stdout or b''


def processes():
    script = "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false); Get-CimInstance Win32_Process | Select-Object ProcessId,ExecutablePath,CommandLine | ConvertTo-Json -Compress"
    data = json.loads(command(['powershell.exe', '-NoProfile', '-Command', script]).decode('utf-8-sig'))
    return data if isinstance(data, list) else [data]


def owned_service(row, name):
    executable = (row.get('ExecutablePath') or '').casefold().replace('\\', '/')
    args = row.get('CommandLine') or ''
    allowed = {path.as_posix().casefold() for path in (
        ROOT / '.venv/Scripts/python.exe', ROOT / '.venv/Scripts/pythonw.exe',
        Path(sys.base_prefix, 'python.exe'), Path(sys.base_prefix, 'pythonw.exe'))}
    return executable in allowed and bool(re.search(r'-m\s+releasepass\.serve\s+' + name + r'(?:\s|$)', args))


def service_rows(name):
    return [row for row in processes() if owned_service(row, name)]


def listening(port):
    with socket.socket() as connection:
        connection.settimeout(.3)
        return connection.connect_ex(('127.0.0.1', port)) == 0


def alive(pid):
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False
    code = ctypes.c_ulong()
    kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    try:
        return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
    finally:
        kernel.CloseHandle(handle)


def oracle_running():
    from .oracle_runtime import event_api, event_name
    kernel = event_api()
    handle = kernel.OpenEventW(0x00100002, False, event_name(DATA / 'oracle-card'))
    if handle:
        kernel.CloseHandle(handle)
    return bool(handle)


def card_snapshot(client):
    from . import protocol as wire
    from .pcsc import checked
    checked(client.transmit(bytes.fromhex('00A4040009F052454C5041535301')))
    info = wire.decode_info(checked(client.transmit(wire.command(0x10))))
    point = checked(client.transmit(wire.command(0x11)))
    # No PIN guesses, signatures or counter increments are needed for verification.
    return {'info': info, 'public_key_sha256': hashlib.sha256(point).hexdigest()}


def stop_service(name, *, legacy_guard=False):
    rows = service_rows(name)
    if not rows:
        return
    metadata = DATA / f'{name}.service.json'
    graceful = metadata.exists() and json.loads(metadata.read_text()).get('pid') in [r['ProcessId'] for r in rows]
    if graceful:
        (DATA / f'{name}.stop.request').write_text('full-backup')
        deadline = time.monotonic() + 320
        while any(alive(row['ProcessId']) for row in rows):
            if time.monotonic() > deadline:
                raise RuntimeError('FULL_BACKUP_SERVICE_DRAIN_TIMEOUT')
            time.sleep(.25)
    else:
        if not legacy_guard:
            raise RuntimeError('FULL_BACKUP_LEGACY_SERVICE_REQUIRES_IDLE_GUARD')
        # One-time transition from the previous launcher, under a DB writer fence
        # and exclusive idle card connection; never force-stop an active runner.
        for row in reversed(rows):
            current = next((p for p in processes() if p['ProcessId'] == row['ProcessId']), None)
            if current and owned_service(current, name):
                command(['powershell.exe', '-NoProfile', '-Command',
                         f"Stop-Process -Id {int(row['ProcessId'])} -ErrorAction Stop"])


def start_service(name, token):
    port = 8000 if name == 'backend' else 8765
    if service_rows(name):
        if listening(port):
            return
        raise RuntimeError('FULL_BACKUP_SERVICE_STILL_STOPPING')
    env = os.environ.copy()
    env['RELEASEPASS_DATA'] = str(DATA)
    env['RELEASEPASS_BACKUP_RESUME'] = token
    with (DATA / f'{name}.stdout.log').open('ab') as stdout, (DATA / f'{name}.stderr.log').open('ab') as stderr:
        process = subprocess.Popen([sys.executable, '-E', '-m', 'releasepass.serve', name], cwd=ROOT,
                                   stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                   env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError('FULL_BACKUP_SERVICE_RESTART_FAILED: ' + name)
        try:
            result = httpx.get(f'http://127.0.0.1:{port}/health', timeout=1, trust_env=False)
            if result.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(.25)
    raise RuntimeError('FULL_BACKUP_SERVICE_RESTART_TIMEOUT: ' + name)


def restore_services(state, runtime):
    from .postgres_runtime import start
    errors = []
    def attempt(action):
        try:
            action()
        except Exception as error:
            errors.append(str(error) if isinstance(error, RuntimeError) else type(error).__name__)
    if state['postgres']:
        attempt(lambda: start(runtime))
    if state['oracle'] and not oracle_running():
        def start_oracle():
            env = os.environ.copy()
            env['RELEASEPASS_BACKUP_RESUME'] = state['token']
            command([sys.executable, '-E', '-m', 'releasepass.oracle_runtime', 'start'], cwd=ROOT, env=env)
        attempt(start_oracle)
    for name in ('backend', 'bridge'):
        if state[name]:
            attempt(lambda name=name: start_service(name, state['token']))
    if errors:
        raise RuntimeError('FULL_BACKUP_RESUME_FAILED: ' + '; '.join(errors))
    (DATA / 'full-backup-maintenance.json').unlink(missing_ok=True)


def selected_files():
    selected = set()
    def add_tree(path):
        if not path.exists():
            return
        for file in path.rglob('*'):
            if not file.is_file() or file.is_symlink() or file.is_junction():
                continue
            relative = file.relative_to(ROOT)
            if any(part in ('__pycache__', '.jcide', '.gradle', 'bin', 'node_modules') for part in relative.parts):
                # Native Oracle runtime/bin and SDK/bin are required for recovery.
                if relative.parts[0] != 'tools':
                    continue
            if file.suffix in ('.log', '.pid', '.lock', '.pyc', '.tmp'):
                continue
            if file.name in ('postmaster.pid', 'postmaster.opts') or file.name.endswith('.stop.request'):
                continue
            selected.add(file)
    for name in ('releasepass', 'scripts', 'docs', 'tests', 'card', 'android-demo', 'simulator-demo',
                 'build/card', 'tools/OracleJCDK26'):
        add_tree(ROOT / name)
    for name in ('artifacts', 'fixtures', 'runner', 'oracle', 'oracle-card', 'oracle-cards', 'postgres', 'android-demo', 'card-controls-recovery'):
        add_tree(DATA / name)
    for file in DATA.iterdir():
        if file.is_file() and not file.name.startswith(('full-backup-', 'backup-last-', 'backup-schema-')):
            if file.suffix not in ('.log', '.pid', '.lock') and not file.name.endswith(('.service.json', '.stop.request')):
                selected.add(file)
    for file in ROOT.iterdir():
        if file.is_file() and file.suffix in ('.md', '.txt', '.jcsln'):
            selected.add(file)
    for name in ('releasepass-demo.apk', 'releasepass-demo.json'):
        file = ROOT / 'build/android-demo' / name
        if file.exists():
            selected.add(file)
    for name in ('full-backup.json', 'full-backup-task.xml'):
        if (DATA / name).exists():
            selected.add(DATA / name)
    return sorted(selected)


class EncryptedWriter:
    """Non-seekable ZIP target: plaintext never lands in a backup file."""
    def __init__(self, output, key):
        self.output, self.position = output, 0
        nonce = secrets.token_bytes(12)
        output.write(MAGIC + nonce)
        self.encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
        self.encryptor.authenticate_additional_data(AAD)
    def write(self, value):
        self.output.write(self.encryptor.update(value))
        self.position += len(value)
        return len(value)
    def tell(self): return self.position
    def flush(self): self.output.flush()
    def close_encryption(self):
        self.output.write(self.encryptor.finalize())
        self.output.write(self.encryptor.tag)
        self.output.flush()
        os.fsync(self.output.fileno())


def hash_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def create_archive(path, key, manifest, dump, database_key):
    entries = {}
    # PostgreSQL also requires its empty internal directories after extraction.
    cluster = DATA / 'postgres/cluster'
    manifest['directories'] = [p.relative_to(ROOT).as_posix() for p in [cluster, *cluster.rglob('*')]
                               if p.is_dir() and not p.is_symlink() and not p.is_junction()]
    with Path(path).open('xb') as output:
        writer = EncryptedWriter(output, key)
        with zipfile.ZipFile(writer, 'w', compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            for file in selected_files():
                relative = file.relative_to(ROOT).as_posix()
                before = file.stat()
                digest = hashlib.sha256()
                size = 0
                with file.open('rb') as source, archive.open(relative, 'w', force_zip64=True) as destination:
                    for block in iter(lambda: source.read(1024 * 1024), b''):
                        destination.write(block)
                        digest.update(block)
                        size += len(block)
                after = file.stat()
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise RuntimeError('FULL_BACKUP_FILE_CHANGED_DURING_COPY')
                entries[relative] = {'sha256': digest.hexdigest(), 'size': size}
            archive.writestr('recovery/database.dump', dump)
            archive.writestr('recovery/database-key.bin', database_key)
            manifest['files'] = entries
            archive.writestr('recovery/manifest.json', json.dumps(manifest).encode('utf-8'))
        writer.close_encryption()
    return manifest


def decrypted_zip(path, key):
    # Keep decrypted compressed bytes in memory; authentication precedes extraction.
    with Path(path).open('rb') as source:
        if source.read(len(MAGIC)) != MAGIC:
            raise RuntimeError('FULL_BACKUP_FORMAT_INVALID')
        nonce = source.read(12)
        source.seek(-16, 2)
        tag = source.read(16)
        remaining = source.tell() - 16 - len(MAGIC) - 12
        source.seek(len(MAGIC) + 12)
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        decryptor.authenticate_additional_data(AAD)
        plain = io.BytesIO()
        try:
            while remaining:
                block = source.read(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError('Truncated backup')
                plain.write(decryptor.update(block))
                remaining -= len(block)
            plain.write(decryptor.finalize())
        except Exception:
            raise RuntimeError('FULL_BACKUP_AUTHENTICATION_FAILED') from None
    plain.seek(0)
    return zipfile.ZipFile(plain)


def validate_members(archive):
    names = archive.namelist()
    if len(names) != len(set(names)):
        raise RuntimeError('FULL_BACKUP_DUPLICATE_MEMBER')
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
            raise RuntimeError('FULL_BACKUP_UNSAFE_MEMBER')


def archive_manifest(path, key):
    with decrypted_zip(path, key) as archive:
        validate_members(archive)
        return json.loads(archive.read('recovery/manifest.json'))


def free_port():
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        return server.getsockname()[1]


def verify_archive(path, key, runtime):
    # Only this fresh private directory is removed by TemporaryDirectory on exit.
    parent = ROOT / 'build/full-restore-checks'
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='restore-', dir=parent) as temporary:
        target = Path(temporary).resolve()
        if target.parent != parent.resolve():
            raise RuntimeError('FULL_RESTORE_TARGET_INVALID')
        username = command(['whoami.exe']).decode().strip()
        command(['icacls.exe', target, '/inheritance:r', '/grant:r', username + ':(OI)(CI)F', 'SYSTEM:(OI)(CI)F'])
        with decrypted_zip(path, key) as archive:
            validate_members(archive)
            manifest = json.loads(archive.read('recovery/manifest.json'))
            for name in manifest.get('directories', []):
                relative = PurePosixPath(name)
                if relative.is_absolute() or '..' in relative.parts or '\\' in name or ':' in name:
                    raise RuntimeError('FULL_BACKUP_UNSAFE_DIRECTORY')
                if not name.startswith('data/postgres/cluster'):
                    raise RuntimeError('FULL_BACKUP_DIRECTORY_SCOPE_INVALID')
                (target / name).mkdir(parents=True, exist_ok=True)
            expected = set(manifest['files']) | {'recovery/database.dump', 'recovery/database-key.bin', 'recovery/manifest.json'}
            if set(archive.namelist()) != expected:
                raise RuntimeError('FULL_RESTORE_FILE_SET_MISMATCH')
            for name, meta in manifest['files'].items():
                destination = target / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, destination.open('xb') as output:
                    shutil.copyfileobj(source, output, 1024 * 1024)
                if destination.stat().st_size != meta['size'] or hash_file(destination) != meta['sha256']:
                    raise RuntimeError('FULL_RESTORE_FILE_HASH_MISMATCH')
            database_key = archive.read('recovery/database-key.bin')
            dump = archive.read('recovery/database.dump')
            if hashlib.sha256(dump).hexdigest() != manifest['database']['dump_sha256']:
                raise RuntimeError('FULL_RESTORE_DUMP_HASH_MISMATCH')
        cluster = target / 'data/postgres/cluster'
        pg_port = free_port()
        bin_dir = Path(runtime['bin_dir'])
        started = False
        try:
            try:
                command([bin_dir / 'pg_ctl.exe', '-D', cluster, '-l', target / 'postgres-restore.log',
                         '-o', f'-p {pg_port} -h 127.0.0.1', '-w', '-t', '30', 'start'])
            except Exception:
                log = target / 'postgres-restore.log'
                if log.exists():
                    dbbackup.atomic_write(ROOT / 'build/reports/full-backup-restore-error.log', log.read_bytes())
                raise
            started = True
            configuration = json.loads((target / 'data/database.json').read_text())
            dsn = load_secret(target / 'data/postgres/connection.dpapi').decode()
            with psycopg.connect(make_conninfo(dsn, port=pg_port)) as connection:
                actual = dbbackup.inventory(connection, manifest['database']['schema'],
                                            DatabaseCipher(database_key, configuration['schema']))
                if actual != manifest['database']['tables']:
                    raise RuntimeError('FULL_RESTORE_DATABASE_MISMATCH')
        finally:
            status = subprocess.run([str(bin_dir / 'pg_ctl.exe'), '-D', str(cluster), 'status'],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            if started or status.returncode == 0:
                command([bin_dir / 'pg_ctl.exe', '-D', cluster, '-m', 'fast', '-w', 'stop'])
        journal = target / 'data/runner/journal.db'
        if journal.exists():
            connection = sqlite3.connect(journal)
            try:
                if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise RuntimeError('FULL_RESTORE_JOURNAL_INVALID')
            finally:
                connection.close()
        from . import oracle_runtime as oracle
        previous = oracle.ROOT, oracle.SDK
        oracle.ROOT, oracle.SDK = target, target / 'tools/OracleJCDK26/simulator'
        restored = oracle.OracleRuntime(target / 'data/oracle-card', free_port(),
                                        cap_path=target / 'build/card/releasepass/card/javacard/card.cap')
        try:
            restored.start(create=False)
            with restored.client() as client:
                card = card_snapshot(client)
            if manifest['card'] and card != manifest['card']:
                raise RuntimeError('FULL_RESTORE_ORACLE_IDENTITY_MISMATCH')
        finally:
            restored.stop()
            oracle.ROOT, oracle.SDK = previous
        # Check every backend artifact named by the DB against restored APK bytes.
        artifacts = manifest['artifacts']
        for artifact in artifacts:
            if not re.fullmatch(r'[a-f0-9]{64}\.apk', artifact['storage_key']):
                raise RuntimeError('FULL_RESTORE_ARTIFACT_PATH_INVALID')
            blob = target / 'data/artifacts/blobs' / artifact['storage_key']
            if not blob.is_file() or hash_file(blob) != artifact['sha256']:
                raise RuntimeError('FULL_RESTORE_ARTIFACT_MISMATCH')
        return {'restore_verified': True, 'files_verified': len(manifest['files']),
                'tables': len(actual), 'rows': sum(x['rows'] for x in actual.values()),
                'oracle_nvm_verified': True, 'oracle_identity_key_retries_preserved': bool(manifest['card']),
                'runner_journal_verified': journal.exists(), 'apk_artifacts_verified': len(artifacts)}


def archives(root, bucket, key):
    directory = Path(root).resolve() / bucket
    if bucket not in BUCKETS or directory.is_symlink() or directory.is_junction():
        raise RuntimeError('FULL_BACKUP_RETENTION_PATH_INVALID')
    if not directory.exists():
        return []
    result = []
    for path in directory.iterdir():
        if path.is_file() and not path.is_symlink() and NAME.fullmatch(path.name):
            if path.resolve().parent != directory:
                raise RuntimeError('FULL_BACKUP_RETENTION_PATH_INVALID')
            manifest = archive_manifest(path, key)
            result.append((manifest['created_at'], path, manifest))
    return sorted(result, key=lambda item: item[0], reverse=True)


def prune(root, key):
    removed = []
    for bucket, limit in BUCKETS.items():
        kept = set()
        for _, path, manifest in archives(root, bucket, key):
            date = datetime.fromisoformat(manifest['created_at'])
            group = date.date() if bucket == 'daily' else date.isocalendar()[:2] if bucket == 'weekly' else path.name
            if group in kept or len(kept) >= limit:
                path.unlink()
                removed.append(str(path))
            else:
                kept.add(group)
    return removed


def initialize():
    settings = {'primary': str(ROOT / 'backups/full'), 'mirror': 'E:\\ReleasePassBackups\\full',
                'key': str(DATA / 'backup-key.dpapi'), 'schedule': '21:00 daily Asia/Saigon',
                'scheduler': 'Windows Task Scheduler', 'task': TASK_NAME, 'retention': BUCKETS}
    for root in (settings['primary'], settings['mirror']):
        path = Path(root) / 'backup-key.dpapi'
        wrapped = Path(settings['key']).read_bytes()
        if path.exists() and path.read_bytes() != wrapped:
            raise RuntimeError('FULL_BACKUP_DESTINATION_KEY_MISMATCH')
        dbbackup.atomic_write(path, wrapped)
    dbbackup.write_json(DATA / 'full-backup.json', settings)
    return settings


def run(*, due=False, reason='manual'):
    migrated = ROOT / 'management-web-ReleasePass/.runtime/cutover.json'
    if migrated.exists():
        repo = migrated.parents[1]
        arguments = [str(repo / 'backend/.venv/Scripts/python.exe'), '-B', '-E',
                     str(repo / 'scripts/backup_original_stack.py')]
        if due: arguments.append('--due')
        result = subprocess.run(arguments, cwd=repo, capture_output=True, text=True,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError('SYNCHRONIZED_BACKUP_FAILED; inspect new backend backup logs')
        return json.loads(result.stdout.strip().splitlines()[-1])
    settings = json.loads((DATA / 'full-backup.json').read_text())
    configuration = json.loads((DATA / 'database.json').read_text())
    runtime = json.loads(Path(configuration['runtime']).read_text())
    key = load_secret(settings['key'])
    roots = [Path(settings['primary']).resolve(), Path(settings['mirror']).resolve()]
    if roots[0] == roots[1] or any(a in b.parents for a, b in (roots, roots[::-1])):
        raise RuntimeError('FULL_BACKUP_DESTINATIONS_INVALID')
    with dbbackup.backup_lock(DATA / 'full-backup.json'):
        maintenance = DATA / 'full-backup-maintenance.json'
        if maintenance.exists():
            previous = json.loads(maintenance.read_text())
            if alive(previous['owner_pid']):
                raise RuntimeError('FULL_BACKUP_ALREADY_ACTIVE')
            restore_services(previous, runtime)
        daily = archives(roots[0], 'daily', key)
        if due and daily and dbbackup.schedule_satisfied(daily[0][2]['created_at'], datetime.now(dbbackup.LOCAL_TIME)):
            for bucket in BUCKETS:
                for _, path, _ in archives(roots[0], bucket, key):
                    destination = roots[1] / bucket / path.name
                    if not destination.exists() or hash_file(destination) != hash_file(path):
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        temporary = destination.with_suffix('.tmp')
                        shutil.copyfile(path, temporary)
                        os.replace(temporary, destination)
            return {'status': 'already_backed_up', 'latest': daily[0][2]['created_at']}
        wrapped = Path(settings['key']).read_bytes()
        for root in roots:
            root.mkdir(parents=True, exist_ok=True)
            existing = root / 'backup-key.dpapi'
            if existing.exists() and existing.read_bytes() != wrapped:
                raise RuntimeError('FULL_BACKUP_DESTINATION_KEY_MISMATCH')
            dbbackup.atomic_write(existing, wrapped)
        now = datetime.now(dbbackup.LOCAL_TIME)
        name = 'rpsys-' + now.strftime('%Y%m%dT%H%M%S%f') + '-' + uuid.uuid4().hex[:12] + '.rpsys'
        temporary = roots[0] / (name + '.tmp')
        from .postgres_runtime import start, run_tool
        pg_status = subprocess.run([str(Path(runtime['bin_dir']) / 'pg_ctl.exe'), '-D', runtime['cluster'], 'status'],
                                   capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        state = {'owner_pid': os.getpid(), 'token': secrets.token_hex(32), 'postgres': pg_status.returncode == 0,
                 'oracle': oracle_running(), 'backend': bool(service_rows('backend')), 'bridge': bool(service_rows('bridge'))}
        if listening(9025) and not state['oracle']:
            raise RuntimeError('FULL_BACKUP_UNMANAGED_ORACLE_RUNTIME')
        for name_service, port in (('backend', 8000), ('bridge', 8765)):
            if listening(port) and not state[name_service]:
                raise RuntimeError('FULL_BACKUP_UNMANAGED_PORT')
        dbbackup.write_json(maintenance, state)
        manifest = {'format': 1, 'scope': 'ReleasePass full environment', 'created_at': now.isoformat(),
                    'reason': reason, 'card': None, 'requirements': {'postgres': '18', 'python': '3.12',
                    'java': '25', 'windows_account': 'original DPAPI account or secure key transfer'},
                    'restore_policy': 'Isolated restore; invalidate outstanding rights and reconcile devices before operations'}
        try:
            with dbbackup.backup_lock(DATA / 'backup.json'), ExitStack() as resources:
                start(runtime)
                dsn = load_secret(configuration['connection_secret']).decode()
                fence = psycopg.connect(dsn)
                resources.callback(fence.close)
                fence.execute("SET lock_timeout TO '60s'")
                lock_id = int.from_bytes(hashlib.sha256(('ReleasePass/write/' + configuration['schema']).encode()).digest()[:8], 'big', signed=True)
                # Existing bridge requests/runners must finish before taking the fence.
                legacy = any(not (DATA / f'{service}.service.json').exists()
                             for service in ('backend', 'bridge') if state[service])
                legacy_card = None
                if legacy:
                    active = fence.execute("SELECT count(*) FROM releasepass.deployments WHERE status='STARTED'").fetchone()[0]
                    if active:
                        raise RuntimeError('FULL_BACKUP_LEGACY_RUNNER_ACTIVE')
                    fence.execute('SELECT pg_advisory_xact_lock(%s)', (lock_id,))
                    if state['oracle']:
                        from .pcsc import PCSC, DEFAULT_READER
                        legacy_card = PCSC()
                        resources.callback(legacy_card.close)
                        legacy_card.connect(DEFAULT_READER)
                        manifest['card'] = card_snapshot(legacy_card)
                stop_service('bridge', legacy_guard=legacy)
                # A per-device runner holds this OS lock for its entire execution.
                deadline = time.monotonic() + 300
                for path in (DATA / 'runner').glob('*.lock'):
                    import msvcrt
                    handle = path.open('a+b')
                    resources.callback(handle.close)
                    while True:
                        try:
                            handle.seek(0)
                            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                            break
                        except OSError:
                            if time.monotonic() >= deadline:
                                raise RuntimeError('FULL_BACKUP_RUNNER_DRAIN_TIMEOUT')
                            time.sleep(.5)
                if not legacy:
                    fence.execute('SELECT pg_advisory_xact_lock(%s)', (lock_id,))
                stop_service('backend', legacy_guard=legacy)
                if legacy_card:
                    legacy_card.close()
                if state['oracle']:
                    if manifest['card'] is None:
                        from .pcsc import PCSC, DEFAULT_READER
                        card = PCSC()
                        try:
                            card.connect(DEFAULT_READER)
                            manifest['card'] = card_snapshot(card)
                        finally:
                            card.close()
                    command([sys.executable, '-E', '-m', 'releasepass.oracle_runtime', 'stop'], cwd=ROOT)
                    if oracle_running():
                        raise RuntimeError('FULL_BACKUP_ORACLE_STILL_RUNNING')
                database_key = load_secret(configuration['encryption_key'])
                with psycopg.connect(dsn) as snapshot:
                    snapshot.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                    token = snapshot.execute('SELECT pg_export_snapshot()').fetchone()[0]
                    tables = dbbackup.inventory(snapshot, configuration['schema'], DatabaseCipher(database_key, configuration['schema']))
                    artifacts = snapshot.execute('SELECT storage_key,sha256 FROM releasepass.artifacts').fetchall()
                    manifest['artifacts'] = [{'storage_key': x[0], 'sha256': x[1]} for x in artifacts]
                    dump = dbbackup.tool(Path(runtime['bin_dir']) / 'pg_dump.exe',
                        ['--format=custom', '--no-owner', '--no-acl', '--schema=' + configuration['schema'], '--snapshot=' + token], dsn)
                    manifest['database'] = {'schema': configuration['schema'], 'tables': tables,
                                            'dump_sha256': hashlib.sha256(dump).hexdigest()}
                fence.close()
                run_tool([Path(runtime['bin_dir']) / 'pg_ctl.exe', '-D', runtime['cluster'], '-m', 'fast', '-w', 'stop'])
                create_archive(temporary, key, manifest, dump, database_key)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        finally:
            # Restore exactly the components that were running, even if copy fails.
            # A failed restart leaves the state file for a later recovery attempt.
            try:
                restore_services(state, runtime)
            except Exception:
                raise
        try:
            verified = verify_archive(temporary, key, runtime)
            bucket = 'prechange' if reason.startswith('pre-') else 'daily'
            buckets = [bucket]
            weeks = archives(roots[0], 'weekly', key)
            if bucket == 'daily' and (not weeks or datetime.fromisoformat(weeks[0][2]['created_at']).isocalendar()[:2] != now.isocalendar()[:2]):
                buckets.append('weekly')
            digest = hash_file(temporary)
            paths = []
            for root in roots:
                for selected in buckets:
                    destination = root / selected / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    staged = destination.with_suffix('.tmp')
                    shutil.copyfile(temporary, staged)
                    if hash_file(staged) != digest:
                        raise RuntimeError('FULL_BACKUP_REPLICA_MISMATCH')
                    os.replace(staged, destination)
                    paths.append(str(destination))
            removed = []
            for root in roots:
                removed.extend(prune(root, key))
            result = {'status': 'ok', 'created_at': now.isoformat(), 'reason': reason,
                      'encryption': 'AES-256-GCM', **verified, 'files': paths, 'removed': removed,
                      'sha256': digest, 'services_resumed': True, 'scheduler': 'Windows Task Scheduler'}
            dbbackup.write_json(DATA / 'full-backup-last-success.json', result)
            (DATA / 'full-backup-last-error.json').unlink(missing_ok=True)
            return result
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['init', 'run', 'verify', 'before-update'])
    parser.add_argument('--due', action='store_true')
    parser.add_argument('--file', type=Path)
    args, update = parser.parse_known_args()
    if args.action == 'before-update':
        update = update[1:] if update[:1] == ['--'] else update
        if not update:
            parser.error('before-update requires -- followed by a command')
    elif update:
        parser.error('Unexpected arguments')
    try:
        if args.action == 'init':
            result = initialize()
        elif args.action == 'verify':
            if not args.file:
                parser.error('verify requires --file')
            settings = json.loads((DATA / 'full-backup.json').read_text())
            configuration = json.loads((DATA / 'database.json').read_text())
            runtime = json.loads(Path(configuration['runtime']).read_text())
            result = verify_archive(args.file, load_secret(settings['key']), runtime)
        else:
            result = run(due=args.due, reason='pre-update' if args.action == 'before-update' else 'scheduled' if args.due else 'manual')
        if sys.stdout:
            print(json.dumps(result))
        if args.action == 'before-update':
            raise SystemExit(subprocess.call(update, cwd=ROOT, shell=False))
    except Exception as error:
        detail = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        dbbackup.write_json(DATA / 'full-backup-last-error.json',
                           {'at': datetime.now(dbbackup.LOCAL_TIME).isoformat(), 'error': detail})
        if sys.stderr:
            print(json.dumps({'status': 'failed', 'error': detail}), file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
