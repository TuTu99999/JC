import json
from pathlib import Path
import re
import zipfile

import pytest

from releasepass import backup_escrow as escrow
from releasepass import full_backup as full
from releasepass.database_crypto import load_secret, save_secret

PASS = 'K7QXM-2PAB4-ZZ9RT-HC3VW-0NJ5D-Q8MYE'


@pytest.fixture(autouse=True)
def fast_scrypt(monkeypatch):
    monkeypatch.setattr(escrow, 'SCRYPT', {'n': 2 ** 14, 'r': 8, 'p': 1})


@pytest.fixture
def machine(tmp_path):
    """A backup config with a DPAPI key and D/E-style primary and mirror folders."""
    key = bytes(range(32))
    settings = {'primary': str(tmp_path / 'D/full'), 'mirror': str(tmp_path / 'E/full'),
                'key': str(tmp_path / 'data/backup-key.dpapi')}
    save_secret(settings['key'], key)
    return settings, key


def test_generated_passphrase_is_long_unambiguous_and_unique():
    values = {escrow.generate_passphrase() for _ in range(50)}
    assert len(values) == 50
    for value in values:
        assert re.fullmatch(r'([0-9A-HJKMNP-TV-Z]{5}-){5}[0-9A-HJKMNP-TV-Z]{5}', value)


def test_round_trip_is_case_insensitive_and_hides_the_key():
    key = bytes(range(32))
    sealed = escrow.wrap(key, PASS)
    assert key.hex() not in json.dumps(sealed) and PASS not in json.dumps(sealed)
    assert escrow.unwrap(sealed, PASS) == key
    assert escrow.unwrap(sealed, ' ' + PASS.lower() + ' ') == key
    assert escrow.wrap(key, PASS)['salt'] != sealed['salt']


@pytest.mark.parametrize('change, code', [
    (lambda e: e.update(ciphertext=e['ciphertext'][:-4] + 'AAAA'), 'PASSPHRASE_WRONG_OR_ESCROW_DAMAGED'),
    (lambda e: e.update(salt='AAAAAAAAAAAAAAAAAAAAAA=='), 'PASSPHRASE_WRONG_OR_ESCROW_DAMAGED'),
    (lambda e: e.update(fingerprint='0' * 32), 'ESCROW_FINGERPRINT_MISMATCH'),
    (lambda e: e['params'].update(n=2 ** 10), 'ESCROW_PARAMS_INVALID'),
    (lambda e: e.update(format='other'), 'ESCROW_FORMAT_UNKNOWN'),
])
def test_damaged_or_weakened_escrow_is_rejected(change, code):
    sealed = escrow.wrap(bytes(32), PASS)
    change(sealed)
    with pytest.raises(escrow.EscrowError, match=code):
        escrow.unwrap(sealed, PASS)


def test_wrong_or_short_passphrase_is_rejected():
    sealed = escrow.wrap(bytes(32), PASS)
    with pytest.raises(escrow.EscrowError, match='PASSPHRASE_WRONG'):
        escrow.unwrap(sealed, PASS.replace('K7QXM', 'K7QXN'))
    with pytest.raises(escrow.EscrowError, match='PASSPHRASE_TOO_SHORT'):
        escrow.wrap(bytes(32), 'short')


def test_create_writes_both_copies_and_check_detects_a_rotated_key(machine):
    settings, key = machine
    result = escrow.create(PASS, settings)
    assert len(result['files']) == 2
    for path in escrow.escrow_paths(settings):
        assert escrow.unwrap(json.loads(path.read_text()), PASS) == key
    assert escrow.check(PASS, settings)['fingerprint'] == escrow.fingerprint(key)
    with pytest.raises(escrow.EscrowError, match='PASSPHRASE_WRONG'):
        escrow.check('WRONG-PASSPHRASE-0000000000', settings)
    Path(settings['key']).unlink()
    save_secret(settings['key'], b'n' * 32)  # backup key rotated after the escrow was made
    with pytest.raises(escrow.EscrowError, match='ESCROW_DIFFERENT_KEY'):
        escrow.check(PASS, settings)


def test_lost_machine_restores_key_and_opens_real_archive_format(machine, tmp_path):
    settings, key = machine
    archive = tmp_path / 'D/full/rpstack-test.rpsys'
    archive.parent.mkdir(parents=True)
    with archive.open('wb') as target:
        writer = full.EncryptedWriter(target, key)
        with zipfile.ZipFile(writer, 'w') as content:
            content.writestr('management-web-ReleasePass/.runtime/audit-key.hex', 'ab' * 32)
            content.writestr('recovery/synchronized-database.dump', b'PGDMP')
        writer.close_encryption()
    escrow.create(PASS, settings)
    # Disaster: DPAPI key and the D: copy of the escrow are gone; only E: survives.
    (tmp_path / 'data/backup-key.dpapi').unlink()
    escrow.escrow_paths(settings)[0].unlink()
    result = escrow.restore(escrow.escrow_paths(settings)[1], PASS, settings)
    assert result['status'] == 'ok'
    restored = load_secret(settings['key'])
    assert restored == key
    with full.decrypted_zip(archive, restored) as content:
        assert content.read('recovery/synchronized-database.dump') == b'PGDMP'
        assert content.read('management-web-ReleasePass/.runtime/audit-key.hex') == b'ab' * 32
    assert escrow.restore(escrow.escrow_paths(settings)[1], PASS, settings)['status'] == 'already_installed'


def test_restore_never_overwrites_a_different_installed_key(machine):
    settings, key = machine
    escrow.create(PASS, settings)
    Path(settings['key']).unlink()
    save_secret(settings['key'], b'x' * 32)
    with pytest.raises(escrow.EscrowError, match='DIFFERENT_BACKUP_KEY_INSTALLED'):
        escrow.restore(escrow.escrow_paths(settings)[0], PASS, settings)
    assert load_secret(settings['key']) == b'x' * 32


def test_cli_reports_errors_without_traceback(machine, monkeypatch, capsys):
    settings, key = machine
    monkeypatch.setattr(escrow, '_settings', lambda: settings)
    monkeypatch.setenv(escrow.ENV, PASS)
    assert escrow.main(['create']) == 0
    assert escrow.main(['check']) == 0
    monkeypatch.setenv(escrow.ENV, 'WRONG-PASSPHRASE-0000000000')
    assert escrow.main(['check']) == 1
    lines = [json.loads(line) for line in capsys.readouterr().out.strip().splitlines()]
    assert [line['status'] for line in lines] == ['ok', 'ok', 'error']
    assert PASS not in json.dumps(lines)
