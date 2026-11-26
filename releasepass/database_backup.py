"""Encrypted logical PostgreSQL backups, restore verification and bounded retention."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import uuid
import zipfile

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .database_crypto import DatabaseCipher, PROTECTED_FIELDS, load_secret, save_secret
from .database_migration import row_digest


ROOT = Path(__file__).resolve().parents[1]
LOCAL_TIME = timezone(timedelta(hours=7))
MAGIC = b'RPDB1\x00'
AAD = b'ReleasePass/PostgreSQL/backup/v1'
NAME = re.compile(r'rpdb-\d{8}T\d{12}-[a-f0-9]{12}\.rpbak')
BUCKETS = {'daily': 7, 'weekly': 4, 'prechange': 7}


def atomic_write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('xb') as output:
            output.write(value)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, json.dumps(value, indent=2, ensure_ascii=False).encode('utf-8'))


@contextmanager
def backup_lock(config_path):
    # OS advisory lock releases on a crash; the lock file can safely remain.
    path = Path(config_path).with_suffix('.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0)
        handle.write(b'0')
        handle.flush()
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError('BACKUP_ALREADY_RUNNING') from None
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def tool(binary, arguments, dsn=None, *, content=None):
    env = os.environ.copy()
    # Passwords are supplied to libpq in the child environment, never argv/logs.
    for key in list(env):
        if key.startswith('PG'):
            del env[key]
    if dsn:
        fields = conninfo_to_dict(dsn)
        for name in ('host', 'port', 'user', 'password', 'dbname'):
            if name in fields:
                env['PG' + ('DATABASE' if name == 'dbname' else name.upper())] = fields[name]
    env['PGCONNECT_TIMEOUT'] = '15'
    result = subprocess.run([str(binary), *arguments], input=content,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env, timeout=300,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode:
        raise RuntimeError('BACKUP_TOOL_FAILED: ' + Path(binary).name)
    return result.stdout


def inventory(connection, schema, cipher=None):
    tables = connection.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema=%s "
        "AND table_type='BASE TABLE' ORDER BY table_name", (schema,)).fetchall()
    result = {}
    for (table,) in tables:
        cursor = connection.execute(sql.SQL('SELECT * FROM {}').format(sql.Identifier(schema, table)))
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()
        result[table] = {'rows': len(rows), 'sha256': row_digest(rows), 'columns': columns}
        if cipher:
            for values in rows:
                row = dict(zip(columns, values))
                for column, identities in PROTECTED_FIELDS.get(table, {}).items():
                    cipher.decrypt(table, column, tuple(row[name] for name in identities), row[column])
    return result


def encode_bundle(dump, manifest, database_key, backup_key):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('database.dump', dump)
        archive.writestr('manifest.json', json.dumps(manifest).encode('utf-8'))
        archive.writestr('database-key.bin', database_key)
    nonce = secrets.token_bytes(12)
    return MAGIC + nonce + AESGCM(backup_key).encrypt(nonce, stream.getvalue(), AAD)


def decode_bundle(encrypted, backup_key):
    if not encrypted.startswith(MAGIC):
        raise RuntimeError('BACKUP_FORMAT_INVALID')
    try:
        offset = len(MAGIC)
        value = AESGCM(backup_key).decrypt(encrypted[offset:offset + 12], encrypted[offset + 12:], AAD)
        with zipfile.ZipFile(io.BytesIO(value)) as archive:
            dump = archive.read('database.dump')
            manifest = json.loads(archive.read('manifest.json'))
            database_key = archive.read('database-key.bin')
        if hashlib.sha256(dump).hexdigest() != manifest['dump_sha256'] or len(database_key) != 32:
            raise ValueError('Invalid bundle')
        return dump, manifest, database_key
    except Exception:
        raise RuntimeError('BACKUP_AUTHENTICATION_FAILED') from None


def verify_restore(dump, manifest, database_key, configuration, runtime):
    """Restore into a fresh database, compare every row and decrypt protected fields."""
    temporary_name = 'rp_restore_' + uuid.uuid4().hex
    admin_dsn = load_secret(runtime['admin_secret']).decode('utf-8')
    source_dsn = load_secret(configuration['connection_secret']).decode('utf-8')
    owner = conninfo_to_dict(source_dsn)['user']
    restored_dsn = make_conninfo(source_dsn, dbname=temporary_name)
    created = False
    try:
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            admin.execute(sql.SQL('CREATE DATABASE {} OWNER {} TEMPLATE template0').format(
                sql.Identifier(temporary_name), sql.Identifier(owner)))
            created = True
        tool(Path(runtime['bin_dir']) / 'pg_restore.exe',
             ['--dbname=' + temporary_name, '--no-owner', '--no-acl', '--exit-on-error',
              '--single-transaction'], restored_dsn, content=dump)
        with psycopg.connect(restored_dsn) as restored:
            restored.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            actual = inventory(restored, manifest['schema'], DatabaseCipher(database_key, manifest['schema']))
            if actual != manifest['tables']:
                raise RuntimeError('BACKUP_RESTORE_CONTENT_MISMATCH')
        return {'restore_verified': True, 'tables': len(actual),
                'rows': sum(table['rows'] for table in actual.values()),
                'encrypted_fields_readable': True}
    finally:
        if created:
            # Only the fresh database generated above is ever dropped.
            if not re.fullmatch(r'rp_restore_[a-f0-9]{32}', temporary_name):
                raise RuntimeError('RESTORE_DATABASE_NAME_INVALID')
            with psycopg.connect(admin_dsn, autocommit=True) as admin:
                admin.execute(sql.SQL('DROP DATABASE {} WITH (FORCE)').format(sql.Identifier(temporary_name)))


def valid_archives(root, bucket, key):
    directory = Path(root).resolve() / bucket
    if bucket not in BUCKETS or directory.is_symlink():
        raise RuntimeError('BACKUP_RETENTION_PATH_INVALID')
    if not directory.exists():
        return []
    found = []
    for path in directory.iterdir():
        if path.is_file() and not path.is_symlink() and NAME.fullmatch(path.name):
            if path.resolve().parent != directory:
                raise RuntimeError('BACKUP_RETENTION_PATH_INVALID')
            _, manifest, _ = decode_bundle(path.read_bytes(), key)
            found.append((manifest['created_at'], path, manifest))
    return sorted(found, key=lambda item: item[0], reverse=True)


def prune(root, key):
    removed = []
    for bucket, count in BUCKETS.items():
        kept = set()
        for _, path, manifest in valid_archives(root, bucket, key):
            date = datetime.fromisoformat(manifest['created_at'])
            group = date.date() if bucket == 'daily' else date.isocalendar()[:2] if bucket == 'weekly' else path.name
            if group in kept or len(kept) >= count:
                path.unlink()
                removed.append(str(path))
            else:
                kept.add(group)
    return removed


def schedule_satisfied(created_at, now):
    target = now.replace(hour=21, minute=0, second=0, microsecond=0)
    if now < target:
        target -= timedelta(days=1)
    return datetime.fromisoformat(created_at) >= target


def _run(config_path, reason='manual', due=False):
    settings = json.loads(Path(config_path).read_text(encoding='utf-8'))
    configuration = json.loads(Path(settings['database_config']).read_text(encoding='utf-8'))
    runtime = json.loads(Path(configuration['runtime']).read_text(encoding='utf-8'))
    from .postgres_runtime import start
    start(runtime)
    now = datetime.now(LOCAL_TIME)
    roots = [Path(settings['primary']).resolve(), Path(settings['mirror']).resolve()]
    if roots[0] == roots[1] or roots[0] in roots[1].parents or roots[1] in roots[0].parents:
        raise RuntimeError('BACKUP_DESTINATIONS_MUST_BE_SEPARATE')
    backup_key = load_secret(settings['key'])
    wrapped = Path(settings['key']).read_bytes()
    # Both destinations must be writable before claiming success or pruning history.
    for root in roots:
        root.mkdir(parents=True, exist_ok=True)
        existing = root / 'backup-key.dpapi'
        if existing.exists() and existing.read_bytes() != wrapped:
            raise RuntimeError('BACKUP_DESTINATION_KEY_MISMATCH')
        atomic_write(existing, wrapped)
    daily = valid_archives(roots[0], 'daily', backup_key)
    if due and daily:
        # A run before 21:00 catches up the previous day's missed scheduled backup.
        if schedule_satisfied(daily[0][2]['created_at'], now):
            # Repair a missing replica before returning an already-complete result.
            for bucket in BUCKETS:
                for _, path, _ in valid_archives(roots[0], bucket, backup_key):
                    destination = roots[1] / bucket / path.name
                    if not destination.exists() or destination.read_bytes() != path.read_bytes():
                        atomic_write(destination, path.read_bytes())
            return {'status': 'already_backed_up', 'latest': daily[0][2]['created_at']}
    dsn = load_secret(configuration['connection_secret']).decode('utf-8')
    database_key = load_secret(configuration['encryption_key'])
    schema = configuration['schema']
    if not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', schema):
        raise RuntimeError('DATABASE_SCHEMA_INVALID')
    with psycopg.connect(dsn) as source:
        source.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        snapshot = source.execute('SELECT pg_export_snapshot()').fetchone()[0]
        tables = inventory(source, schema, DatabaseCipher(database_key, schema))
        if not tables:
            raise RuntimeError('BACKUP_SCHEMA_EMPTY')
        dump = tool(Path(runtime['bin_dir']) / 'pg_dump.exe',
                    ['--format=custom', '--no-owner', '--no-acl', '--strict-names',
                     '--schema=' + schema, '--snapshot=' + snapshot], dsn)
    manifest = {'format': 1, 'created_at': now.isoformat(), 'schema': schema, 'reason': reason,
                'dump_sha256': hashlib.sha256(dump).hexdigest(), 'tables': tables,
                'scope': 'PostgreSQL schema and database field key; excludes Oracle NVM, APKs and runner journal'}
    encrypted = encode_bundle(dump, manifest, database_key, backup_key)
    dump_check, manifest_check, key_check = decode_bundle(encrypted, backup_key)
    verified = verify_restore(dump_check, manifest_check, key_check, configuration, runtime)
    name = 'rpdb-' + now.strftime('%Y%m%dT%H%M%S%f') + '-' + uuid.uuid4().hex[:12] + '.rpbak'
    bucket = 'prechange' if reason.startswith('pre-') else 'daily'
    buckets = [bucket]
    if bucket == 'daily':
        weekly = valid_archives(roots[0], 'weekly', backup_key)
        if not weekly or datetime.fromisoformat(weekly[0][2]['created_at']).isocalendar()[:2] != now.isocalendar()[:2]:
            buckets.append('weekly')
    paths = []
    for root in roots:
        for selected in buckets:
            destination = root / selected / name
            atomic_write(destination, encrypted)
            if destination.read_bytes() != encrypted:
                raise RuntimeError('BACKUP_REPLICA_VERIFICATION_FAILED')
            decode_bundle(destination.read_bytes(), backup_key)
            paths.append(str(destination))
    # Retention starts only after a verified restore and two verified encrypted copies.
    removed = []
    for root in roots:
        removed.extend(prune(root, backup_key))
    report = {'status': 'ok', 'created_at': now.isoformat(), 'reason': reason,
              'encryption': 'AES-256-GCM', **verified, 'files': paths, 'removed': removed,
              'sha256': hashlib.sha256(encrypted).hexdigest(), 'timezone': 'Asia/Saigon'}
    write_json(Path(config_path).with_name('backup-last-success.json'), report)
    return report


def run(config_path=ROOT / 'data/backup.json', *, reason='manual', due=False):
    with backup_lock(config_path):
        try:
            return _run(config_path, reason=reason, due=due)
        except Exception as error:
            # Store a safe diagnostic; never log DSNs, passwords or plaintext values.
            write_json(Path(config_path).with_name('backup-last-error.json'),
                       {'at': datetime.now(LOCAL_TIME).isoformat(), 'type': type(error).__name__})
            raise


def initialize(config_path=ROOT / 'data/backup.json', mirror=Path('E:/ReleasePassBackups/postgresql')):
    config_path = Path(config_path).resolve()
    if config_path.exists():
        return {'status': 'already_configured', 'config': str(config_path)}
    key_path = config_path.with_name('backup-key.dpapi')
    if not key_path.exists():
        save_secret(key_path, secrets.token_bytes(32))
    load_secret(key_path)
    settings = {'database_config': str(config_path.with_name('database.json')),
                'primary': str(ROOT / 'backups/postgresql'), 'mirror': str(Path(mirror).resolve()),
                'key': str(key_path), 'schedule': '21:00 daily', 'timezone': 'Asia/Saigon',
                'retention': BUCKETS, 'scope': 'PostgreSQL database, excluding Oracle NVM/APKs/runner journal'}
    # Confirm replica access before enabling pre-migration enforcement.
    wrapped = key_path.read_bytes()
    for root in (settings['primary'], settings['mirror']):
        destination = Path(root) / 'backup-key.dpapi'
        if destination.exists() and destination.read_bytes() != wrapped:
            raise RuntimeError('BACKUP_DESTINATION_KEY_MISMATCH')
        atomic_write(destination, wrapped)
    write_json(config_path, settings)
    return {'status': 'configured', 'config': str(config_path), 'primary': settings['primary'],
            'mirror': settings['mirror'], 'schedule': settings['schedule']}


def catch_up(data_dir):
    if (Path(data_dir) / 'full-backup.json').exists():
        return  # Whole-environment scheduling/catch-up now belongs to Windows.
    config_path = Path(data_dir) / 'backup.json'
    if config_path.exists():
        try:
            result = run(config_path, reason='startup-catchup', due=True)
            print(json.dumps({'database_backup': result['status']}))
        except Exception as error:
            # Scheduled backup failures do not prevent access to an unchanged DB.
            # A schema change still fails closed in guard_schema_upgrade.
            print(json.dumps({'database_backup': 'failed', 'error_type': type(error).__name__}), file=sys.stderr)


def schema_fingerprint():
    return hashlib.sha256((ROOT / 'releasepass/store.py').read_bytes()
                          + (ROOT / 'releasepass/postgres.py').read_bytes()).hexdigest()


def guard_schema_upgrade(configuration):
    config_path = ROOT / 'data/backup.json'
    if not config_path.exists():
        return
    settings = json.loads(config_path.read_text(encoding='utf-8'))
    active = json.loads(Path(settings['database_config']).read_text(encoding='utf-8'))
    if configuration != active:
        return  # Isolated test schemas and migration targets have their own lifecycle.
    fingerprint = schema_fingerprint()
    marker = config_path.with_name('backup-schema-version.json')
    if marker.exists() and json.loads(marker.read_text())['fingerprint'] == fingerprint:
        return
    dsn = load_secret(configuration['connection_secret']).decode('utf-8')
    with psycopg.connect(dsn) as connection:
        exists = connection.execute('SELECT 1 FROM information_schema.tables WHERE table_schema=%s LIMIT 1',
                                    (configuration['schema'],)).fetchone()
    if exists:
        run(config_path, reason='pre-schema')


def mark_schema_ready(configuration):
    config_path = ROOT / 'data/backup.json'
    if config_path.exists():
        settings = json.loads(config_path.read_text(encoding='utf-8'))
        if configuration == json.loads(Path(settings['database_config']).read_text(encoding='utf-8')):
            write_json(config_path.with_name('backup-schema-version.json'), {'fingerprint': schema_fingerprint()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action', required=True)
    for action in ('init', 'run', 'verify', 'before-update'):
        selected = actions.add_parser(action)
        selected.add_argument('--config', type=Path, default=ROOT / 'data/backup.json')
        if action == 'init':
            selected.add_argument('--mirror', type=Path, default=Path('E:/ReleasePassBackups/postgresql'))
        elif action == 'run':
            selected.add_argument('--due', action='store_true')
        elif action == 'verify':
            selected.add_argument('--file', type=Path, required=True)
        else:
            selected.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.action == 'init':
        print(json.dumps(initialize(args.config, args.mirror)))
    elif args.action == 'verify':
        settings = json.loads(args.config.read_text(encoding='utf-8'))
        configuration = json.loads(Path(settings['database_config']).read_text(encoding='utf-8'))
        runtime = json.loads(Path(configuration['runtime']).read_text(encoding='utf-8'))
        bundle = decode_bundle(args.file.read_bytes(), load_secret(settings['key']))
        print(json.dumps(verify_restore(*bundle, configuration, runtime)))
    else:
        command = None
        if args.action == 'before-update':
            command = args.command[1:] if args.command[:1] == ['--'] else args.command
            if not command:
                parser.error('before-update requires -- followed by an update command')
        due = getattr(args, 'due', False)
        report = run(args.config, reason='pre-update' if command else 'scheduled' if due else 'manual', due=due)
        print(json.dumps(report))
        if args.action == 'before-update':
            raise SystemExit(subprocess.call(command, cwd=ROOT, shell=False))


if __name__ == '__main__':
    main()
