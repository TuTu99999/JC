from datetime import datetime, timedelta
import io
import json
from pathlib import Path
import zipfile

import pytest

from releasepass import full_backup as full
from releasepass import maintenance


def test_selection_includes_every_virtual_card_image_and_pinned_applet(tmp_path, monkeypatch):
    monkeypatch.setattr(full, 'ROOT', tmp_path)
    monkeypatch.setattr(full, 'DATA', tmp_path/'data')
    folder=tmp_path/'data/oracle-cards/slot'
    folder.mkdir(parents=True)
    for name in ('card.nvm','card.cap','manifest.json','runtime.stderr.log'):
        (folder/name).write_bytes(b'test')
    catalog=folder.parent/'catalog.json'
    catalog.write_text('{}')
    selected=set(full.selected_files())
    assert {catalog,folder/'card.nvm',folder/'card.cap',folder/'manifest.json'} <= selected
    assert folder/'runtime.stderr.log' not in selected


def encrypted_archive(path, manifest, key=b'k' * 32, extra=None):
    with path.open('wb') as target:
        writer = full.EncryptedWriter(target, key)
        with zipfile.ZipFile(writer, 'w') as archive:
            archive.writestr('recovery/manifest.json', json.dumps(manifest))
            archive.writestr('secret.txt', 'private key and PIN material')
            if extra:
                archive.writestr(extra, 'bad')
        writer.close_encryption()


def test_full_archive_authenticates_before_exposing_secrets(tmp_path):
    path = tmp_path / 'backup.rpsys'
    encrypted_archive(path, {'format': 1})
    data = path.read_bytes()
    assert b'private key' not in data
    with full.decrypted_zip(path, b'k' * 32) as archive:
        assert archive.read('secret.txt') == b'private key and PIN material'
    with pytest.raises(RuntimeError, match='AUTHENTICATION_FAILED'):
        full.decrypted_zip(path, b'x' * 32)
    path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    with pytest.raises(RuntimeError, match='AUTHENTICATION_FAILED'):
        full.decrypted_zip(path, b'k' * 32)


@pytest.mark.parametrize('name', ['../outside', '/absolute', 'C:/secret', 'nested\\escape'])
def test_restore_rejects_unsafe_archive_names(tmp_path, name):
    # zipfile normalizes backslashes when writing on Windows; validate the raw
    # member list directly as it could arrive from an archive made elsewhere.
    class Archive:
        def namelist(self): return ['recovery/manifest.json', name]
    with pytest.raises(RuntimeError, match='UNSAFE_MEMBER'):
        full.validate_members(Archive())
    assert not (tmp_path / 'outside').exists()


def test_full_retention_only_deletes_authenticated_managed_archives(tmp_path):
    now = datetime.now(full.dbbackup.LOCAL_TIME)
    for bucket, step in [('daily', 1), ('weekly', 7), ('prechange', 1)]:
        folder = tmp_path / bucket
        folder.mkdir()
        for index in range(9):
            created = now - timedelta(days=index * step)
            name = 'rpsys-' + created.strftime('%Y%m%dT%H%M%S%f') + '-' + f'{index:012x}' + '.rpsys'
            encrypted_archive(folder / name, {'created_at': created.isoformat()})
        (folder / 'unrelated.zip').write_bytes(b'Keep this')
    full.prune(tmp_path, b'k' * 32)
    for bucket, limit in full.BUCKETS.items():
        assert len(list((tmp_path / bucket).glob('*.rpsys'))) == limit
        assert (tmp_path / bucket / 'unrelated.zip').exists()


def test_maintenance_gate_blocks_ui_but_allows_existing_runner_reports(api, tmp_path):
    client = api[0]
    (tmp_path / 'full-backup-maintenance.json').write_text(json.dumps({'token': 'private'}))
    assert client.get('/health').status_code == 200
    assert client.get('/me').status_code == 503
    assert client.get('/me').json()['detail']['code'] == 'BACKUP_IN_PROGRESS'
    # Authentication still applies to allowed runner traffic.
    assert client.get('/runner/jobs/00000000-0000-0000-0000-000000000000').status_code == 401
    with pytest.raises(RuntimeError, match='BACKUP_IN_PROGRESS'):
        maintenance.require_available(tmp_path)


def test_full_file_selection_includes_current_state_and_excludes_transients():
    selected = {file.relative_to(full.ROOT).as_posix() for file in full.selected_files()}
    for name in ('data/oracle-card/card.nvm', 'data/oracle-card/manifest.json',
                 'data/backend-key.pem', 'data/postgres/connection.dpapi',
                 'data/runner/journal.db', 'data/database.json',
                 'build/card/releasepass/card/javacard/card.cap'):
        assert name in selected
    assert any(name.startswith('data/postgres/cluster/base/') for name in selected)
    assert not any('full-backup-maintenance' in name or name.endswith('.lock') for name in selected)
    assert not any(name.startswith(('backups/', '.venv/', 'data/android-user/', 'data/oracle-card-pre-')) for name in selected)


def test_process_stop_filter_does_not_match_other_python_services():
    executable = str(full.ROOT / '.venv/Scripts/python.exe')
    assert full.owned_service({'ExecutablePath': executable, 'CommandLine': 'python -m releasepass.serve backend'}, 'backend')
    windowless=str(Path(full.sys.base_prefix)/'pythonw.exe')
    assert full.owned_service({'ExecutablePath':windowless,'CommandLine':'pythonw -E -m releasepass.serve backend'},'backend')
    assert not full.owned_service({'ExecutablePath': executable, 'CommandLine': 'python -m releasepass.serve bridge'}, 'backend')
    assert not full.owned_service({'ExecutablePath': executable, 'CommandLine': 'python unrelated.py'}, 'backend')
    assert not full.owned_service({'ExecutablePath': 'C:/other/python.exe', 'CommandLine': 'python -m releasepass.serve backend'}, 'backend')


def test_restart_attempts_other_services_and_keeps_recovery_record_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(full, 'DATA', tmp_path)
    marker = tmp_path / 'full-backup-maintenance.json'
    marker.write_text('{}')
    calls = []
    def restart(name, token):
        calls.append(name)
        if name == 'backend':
            raise RuntimeError('backend failed')
    monkeypatch.setattr(full, 'start_service', restart)
    state = {'postgres': False, 'oracle': False, 'backend': True, 'bridge': True, 'token': 'test'}
    with pytest.raises(RuntimeError, match='RESUME_FAILED'):
        full.restore_services(state, {})
    assert calls == ['backend', 'bridge']
    assert marker.exists()


def test_invalid_update_command_does_not_take_backup(monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'argv', ['full-backup', 'before-update', '--'])
    monkeypatch.setattr(full, 'run', lambda *a, **kw: pytest.fail('Unexpected backup'))
    with pytest.raises(SystemExit) as result:
        full.main()
    assert result.value.code == 2
