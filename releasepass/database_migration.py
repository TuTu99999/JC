"""Copy a consistent SQLite snapshot into encrypted PostgreSQL and verify every row."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import time

from psycopg import sql

from .database_crypto import PROTECTED_FIELDS
from .store import Store


ROOT = Path(__file__).resolve().parents[1]


def row_digest(rows):
    encoded = []
    for row in rows:
        values = [({'bytes': bytes(value).hex()} if isinstance(value, (bytes, bytearray, memoryview)) else value)
                  for value in row]
        encoded.append(json.dumps(values, separators=(',', ':'), ensure_ascii=False))
    return hashlib.sha256('\n'.join(sorted(encoded)).encode('utf-8')).hexdigest()


def table_order(source):
    names = {row[0] for row in source.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    dependencies = {name: {row[2] for row in source.execute('PRAGMA foreign_key_list("' + name + '")')}
                    for name in names}
    ordered = []
    while dependencies:
        ready = sorted(name for name, parents in dependencies.items() if parents.issubset(ordered))
        if not ready:
            raise RuntimeError('DATABASE_DEPENDENCY_CYCLE')
        for name in ready:
            ordered.append(name)
            del dependencies[name]
    return ordered


def migrate(source_path, target_config, *, activate=False, backup_dir=None):
    source_path = Path(source_path).resolve()
    if activate:
        for port in (8000, 8765):
            with socket.socket() as probe:
                if probe.connect_ex(('127.0.0.1', port)) == 0:
                    raise RuntimeError('STOP_RELEASEPASS_SERVICES_BEFORE_MIGRATION')
    # Upgrade only the legacy SQLite file using the already supported migrations.
    if (source_path.parent / 'database.json').exists() and activate:
        raise RuntimeError('DATABASE_ALREADY_CONFIGURED')
    Store(source_path)
    target = Store(source_path, database_config=target_config)
    source = sqlite3.connect(source_path, timeout=15)
    source.row_factory = sqlite3.Row
    try:
        source.execute('PRAGMA foreign_keys=ON')
        source.execute('BEGIN IMMEDIATE')
        if source.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise RuntimeError('SOURCE_DATABASE_CORRUPT')
        if source.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('SOURCE_FOREIGN_KEY_CHECK_FAILED')
        tables = table_order(source)
        report = {'provider': 'PostgreSQL', 'field_encryption': 'AES-256-GCM', 'tables': {}}
        with target.connect(write=True) as destination:
            target_tables = set(destination.tables.values())
            if set(tables) != target_tables:
                raise RuntimeError('DATABASE_TABLE_SET_MISMATCH')
            for table in tables:
                columns = [row[1] for row in source.execute('PRAGMA table_info("' + table + '")')]
                selection = ','.join('"' + column + '"' for column in columns)
                rows = source.execute('SELECT ' + selection + ' FROM "' + table + '"').fetchall()
                already = destination.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]
                if already and already != len(rows):
                    raise RuntimeError('TARGET_DATABASE_NOT_EMPTY_OR_MATCHING')
                if not already:
                    placeholders = ','.join('?' for _ in columns)
                    for row in rows:
                        values = []
                        for column in columns:
                            value = row[column]
                            identity_columns = PROTECTED_FIELDS.get(table, {}).get(column)
                            if identity_columns:
                                value = target.seal(table, column, tuple(row[name] for name in identity_columns), value)
                            values.append(value)
                        destination.execute('INSERT INTO "' + table + '" (' + selection + ') VALUES ('
                                            + placeholders + ')', tuple(values))
                copied = destination.execute('SELECT ' + selection + ' FROM "' + table + '"').fetchall()
                digest = row_digest(tuple(row) for row in rows)
                if row_digest(tuple(row.values()) for row in copied) != digest:
                    raise RuntimeError('DATABASE_MIGRATION_CONTENT_MISMATCH: ' + table)
                report['tables'][table] = {'rows': len(rows), 'sha256': digest}
            destination.raw.execute(sql.SQL(
                "SELECT setval(pg_get_serial_sequence(%s,'id'), COALESCE(MAX(id),1), MAX(id) IS NOT NULL) FROM {}.audit")
                .format(sql.Identifier(target.schema)), (target.schema + '.audit',))
        report['all_rows_verified'] = True
        if activate:
            backup_dir = Path(backup_dir or ROOT / 'backups' / time.strftime('postgres-migration-%Y%m%d-%H%M%S'))
            backup_dir.mkdir(parents=True, exist_ok=False)
            backup_path = backup_dir / 'releasepass.sqlite.aesgcm'
            # The source write lock permits readers. SQLite's backup API includes WAL.
            with tempfile.TemporaryDirectory(prefix='releasepass-db-backup-') as temporary:
                snapshot_path = Path(temporary) / 'snapshot.db'
                with closing(sqlite3.connect(source_path)) as reader, closing(sqlite3.connect(snapshot_path)) as snapshot:
                    reader.backup(snapshot)
                    snapshot.execute('PRAGMA journal_mode=DELETE')
                plaintext = snapshot_path.read_bytes()
                encrypted = target.cipher.encrypt('backup', 'sqlite', ('migration-v1',), plaintext)
                backup_path.write_bytes(encrypted)
                if target.cipher.decrypt('backup', 'sqlite', ('migration-v1',), backup_path.read_bytes()) != plaintext:
                    raise RuntimeError('DATABASE_BACKUP_VERIFICATION_FAILED')
            (backup_dir / 'database-key.dpapi').write_bytes(Path(target_config['encryption_key']).read_bytes())
            (backup_dir / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            config_path = source_path.parent / 'database.json'
            temporary_config = config_path.with_suffix('.json.tmp')
            temporary_config.write_text(json.dumps(target_config, indent=2), encoding='utf-8')
            temporary_config.replace(config_path)
            (source_path.parent / 'postgres-required').write_text('PostgreSQL is authoritative.\n', encoding='utf-8')
            report['activated'] = True
            report['legacy_backup'] = str(backup_path)
        source.rollback()
    finally:
        source.close()
    return report


def retire_sqlite(source_path, report):
    """Retain the verified encrypted snapshot, remove the obsolete plaintext source."""
    source_path = Path(source_path).resolve()
    config_path = source_path.parent / 'database.json'
    if not report.get('activated') or not report.get('all_rows_verified') or not config_path.exists():
        raise RuntimeError('VERIFIED_POSTGRES_MIGRATION_REQUIRED')
    store = Store(source_path)
    backup_path = Path(report['legacy_backup'])
    snapshot_bytes = store.cipher.decrypt('backup', 'sqlite', ('migration-v1',), backup_path.read_bytes())
    with tempfile.TemporaryDirectory(prefix='releasepass-db-verify-') as temporary:
        snapshot_path = Path(temporary) / 'snapshot.db'
        snapshot_path.write_bytes(snapshot_bytes)
        with closing(sqlite3.connect(snapshot_path)) as snapshot, closing(sqlite3.connect(source_path)) as source:
            if snapshot.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('SQLITE_BACKUP_CORRUPT')
            source.execute('BEGIN IMMEDIATE')
            for table in table_order(source):
                source_rows = source.execute('SELECT * FROM "' + table + '"').fetchall()
                backup_rows = snapshot.execute('SELECT * FROM "' + table + '"').fetchall()
                if row_digest(source_rows) != row_digest(backup_rows):
                    raise RuntimeError('SQLITE_CHANGED_AFTER_MIGRATION')
            source.rollback()
    for suffix in ('', '-wal', '-shm'):
        obsolete = Path(str(source_path) + suffix)
        if obsolete.parent != source_path.parent:
            raise RuntimeError('SQLITE_RETIRE_PATH_INVALID')
        obsolete.unlink(missing_ok=True)
    report['legacy_plaintext_retired'] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/releasepass.db')
    parser.add_argument('--config', type=Path, default=ROOT / 'data/postgres/database.json')
    parser.add_argument('--activate', action='store_true')
    parser.add_argument('--retire-sqlite', action='store_true')
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding='utf-8'))
    path = ROOT / 'build/reports/postgres-migration.json'
    if args.retire_sqlite:
        report = retire_sqlite(args.source, json.loads(path.read_text(encoding='utf-8')))
    else:
        report = migrate(args.source, config, activate=args.activate)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'verified': report['all_rows_verified'], 'tables': len(report['tables']),
                      'rows': sum(table['rows'] for table in report['tables'].values()),
                      'activated': report.get('activated', False), 'report': str(path)}))


if __name__ == '__main__':
    main()
