"""Backup security, retention and real PostgreSQL restore checks."""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path

import pytest

from releasepass import database_backup as backup


def bundle(at, key=b'b' * 32):
    dump = b'PGDMP private database snapshot'
    manifest = {'created_at': at.isoformat(), 'schema': 'releasepass',
                'dump_sha256': hashlib.sha256(dump).hexdigest(), 'tables': {}}
    return backup.encode_bundle(dump, manifest, b'd' * 32, key)


def test_bundle_encryption_nonce_and_authentication():
    now = datetime.now(backup.LOCAL_TIME)
    first, second = bundle(now), bundle(now)
    assert first != second and b'private database' not in first
    assert backup.decode_bundle(first, b'b' * 32)[0].startswith(b'PGDMP')
    for changed, key in [(first[:-1] + bytes([first[-1] ^ 1]), b'b' * 32), (first, b'x' * 32)]:
        with pytest.raises(RuntimeError, match='BACKUP_AUTHENTICATION_FAILED'):
            backup.decode_bundle(changed, key)


def test_retention_keeps_seven_distinct_days_four_weeks_and_unmanaged_files(tmp_path):
    now = datetime.now(backup.LOCAL_TIME)
    for bucket, step in [('daily', 1), ('weekly', 7), ('prechange', 1)]:
        folder = tmp_path / bucket
        folder.mkdir()
        for index in range(12):
            at = now - timedelta(days=index * step)
            name = 'rpdb-' + at.strftime('%Y%m%dT%H%M%S%f') + '-' + f'{index:012x}' + '.rpbak'
            (folder / name).write_bytes(bundle(at))
        (folder / 'do-not-delete.txt').write_text('Other backup')
    backup.prune(tmp_path, b'b' * 32)
    for bucket, count in backup.BUCKETS.items():
        assert len(list((tmp_path / bucket).glob('*.rpbak'))) == count
        assert (tmp_path / bucket / 'do-not-delete.txt').read_text() == 'Other backup'


def test_invalid_archive_aborts_pruning(tmp_path):
    folder = tmp_path / 'daily'
    folder.mkdir()
    path = folder / 'rpdb-20261124T210000000000-000000000001.rpbak'
    path.write_bytes(b'bad backup')
    with pytest.raises(RuntimeError, match='BACKUP_FORMAT_INVALID'):
        backup.prune(tmp_path, b'b' * 32)
    assert path.exists()


def test_manual_afternoon_backup_does_not_skip_tonights_schedule():
    now = datetime(2026, 11, 24, 21, 0, tzinfo=backup.LOCAL_TIME)
    afternoon = now.replace(hour=17).isoformat()
    assert not backup.schedule_satisfied(afternoon, now)
    assert backup.schedule_satisfied(now.isoformat(), now)
    assert backup.schedule_satisfied(now.isoformat(), now + timedelta(hours=10))
    assert not backup.schedule_satisfied(afternoon, now + timedelta(hours=10))


def test_parallel_backup_lock_fails_without_removing_another_lock(tmp_path):
    path = tmp_path / 'backup.json'
    with backup.backup_lock(path):
        with pytest.raises((RuntimeError, BlockingIOError)):
            with backup.backup_lock(path):
                pass
    with backup.backup_lock(path):
        pass


def test_update_without_command_is_rejected_before_backup(monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'argv', ['backup', 'before-update'])
    monkeypatch.setattr(backup, 'run', lambda *a, **kw: pytest.fail('Backup must not run'))
    with pytest.raises(SystemExit) as result:
        backup.main()
    assert result.value.code == 2


def test_update_command_cannot_run_after_failed_backup(monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'argv', ['backup', 'before-update', '--', 'example-update'])
    def fail(*args, **kwargs):
        raise RuntimeError('mirror unavailable')
    monkeypatch.setattr(backup, 'run', fail)
    monkeypatch.setattr(backup.subprocess, 'call', lambda *a, **kw: pytest.fail('Update must not run'))
    with pytest.raises(RuntimeError, match='mirror unavailable'):
        backup.main()


def test_database_backup_restores_all_rows_and_reads_encrypted_fields(api, tmp_path):
    store = api[1].state.store
    if store.dialect != 'postgresql':
        pytest.skip('Run with --postgres-config')
    from releasepass.database_crypto import save_secret
    config = tmp_path / 'backup.json'
    key = tmp_path / 'backup-key.dpapi'
    save_secret(key, b'k' * 32)
    primary, mirror = tmp_path / 'primary', tmp_path / 'mirror'
    config.write_text(json.dumps({'database_config': str(tmp_path / 'database.json'),
                                 'primary': str(primary), 'mirror': str(mirror), 'key': str(key)}))
    result = backup.run(config)
    assert result['restore_verified'] and result['encrypted_fields_readable']
    assert result['tables'] == 32 and result['rows'] > 0
    first = Path(result['files'][0]).read_bytes()
    assert all(Path(path).read_bytes() == first for path in result['files'])
    # A recent backup catches up a missed 21:00 run and repairs a lost replica.
    mirrored = next((mirror / 'daily').glob('*.rpbak'))
    mirrored.unlink()
    assert backup.run(config, due=True)['status'] == 'already_backed_up'
    assert mirrored.read_bytes() == first


def test_pre_schema_guard_backs_up_only_matching_active_database(tmp_path, monkeypatch):
    root = tmp_path
    (root / 'data').mkdir()
    active = {'schema': 'active'}
    database = root / 'database.json'
    database.write_text(json.dumps(active))
    (root / 'data/backup.json').write_text(json.dumps({'database_config': str(database)}))
    monkeypatch.setattr(backup, 'ROOT', root)
    monkeypatch.setattr(backup, 'schema_fingerprint', lambda: 'v1')
    backup.guard_schema_upgrade({'schema': 'isolated_test'})
    backup.mark_schema_ready(active)
    backup.guard_schema_upgrade(active)
    assert json.loads((root / 'data/backup-schema-version.json').read_text())['fingerprint'] == 'v1'


def test_schema_change_requires_backup_before_marking_ready(tmp_path, monkeypatch):
    (tmp_path / 'data').mkdir()
    active = {'schema': 'active', 'connection_secret': 'protected'}
    database = tmp_path / 'database.json'
    database.write_text(json.dumps(active))
    marker = tmp_path / 'data/backup-schema-version.json'
    marker.write_text(json.dumps({'fingerprint': 'old'}))
    (tmp_path / 'data/backup.json').write_text(json.dumps({'database_config': str(database)}))
    monkeypatch.setattr(backup, 'ROOT', tmp_path)
    monkeypatch.setattr(backup, 'schema_fingerprint', lambda: 'new')
    monkeypatch.setattr(backup, 'load_secret', lambda p: b'connection')
    class Connection:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, *args): return self
        def fetchone(self): return (1,)
    monkeypatch.setattr(backup.psycopg, 'connect', lambda *a, **kw: Connection())
    calls = []
    def failed(config, **kw):
        calls.append(kw['reason'])
        raise RuntimeError('backup unavailable')
    monkeypatch.setattr(backup, 'run', failed)
    with pytest.raises(RuntimeError, match='backup unavailable'):
        backup.guard_schema_upgrade(active)
    assert json.loads(marker.read_text())['fingerprint'] == 'old'
    assert calls == ['pre-schema']
    monkeypatch.setattr(backup, 'run', lambda *a, **kw: calls.append(kw['reason']))
    backup.guard_schema_upgrade(active)
    assert json.loads(marker.read_text())['fingerprint'] == 'old'
    backup.mark_schema_ready(active)
    assert json.loads(marker.read_text())['fingerprint'] == 'new'
