"""Passphrase escrow for the DPAPI-protected full-backup key.

The 21h task keeps using DPAPI. This file lets a new Windows account or machine
recover that key, and with it every encrypted backup archive, from a passphrase
held outside the system. The passphrase is never written anywhere.

  python -m releasepass.backup_escrow create    # new passphrase, shown once
  python -m releasepass.backup_escrow check     # drill: passphrase opens escrow
  python -m releasepass.backup_escrow restore --file <escrow>   # on a new machine
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .database_crypto import load_secret, save_secret

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
NAME = 'backup-key.escrow.json'
FORMAT = 'releasepass.backup-key-escrow.v1'
AAD = FORMAT.encode()
SCRYPT = {'n': 2 ** 17, 'r': 8, 'p': 1}  # ~128 MiB per guess
# Crockford base32: no I, L, O, U, so the passphrase survives being read aloud or copied by hand.
ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
GROUPS, GROUP = 6, 5  # 30 symbols = 150 bits
MIN_LENGTH = 20
ENV = 'RELEASEPASS_BACKUP_PASSPHRASE'


class EscrowError(RuntimeError):
    pass


def generate_passphrase():
    return '-'.join(''.join(secrets.choice(ALPHABET) for _ in range(GROUP)) for _ in range(GROUPS))


def _normalize(passphrase):
    value = passphrase.strip()
    if set(value.upper()) <= set(ALPHABET + '-'):
        value = value.upper()  # generated passphrases are case-insensitive
    if len(value) < MIN_LENGTH:
        raise EscrowError('PASSPHRASE_TOO_SHORT')
    return value.encode('utf-8')


def fingerprint(key):
    return hmac.new(key, b'ReleasePass/backup-key-fingerprint/v1', hashlib.sha256).hexdigest()[:32]


def _kek(passphrase, salt, params):
    return Scrypt(salt=salt, length=32, **params).derive(_normalize(passphrase))


def wrap(key, passphrase):
    if len(key) != 32:
        raise EscrowError('BACKUP_KEY_INVALID')
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    sealed = AESGCM(_kek(passphrase, salt, SCRYPT)).encrypt(nonce, key, AAD)
    encode = lambda value: base64.b64encode(value).decode()
    return {'format': FORMAT, 'kdf': 'scrypt', 'params': SCRYPT, 'salt': encode(salt),
            'nonce': encode(nonce), 'ciphertext': encode(sealed), 'fingerprint': fingerprint(key)}


def unwrap(escrow, passphrase):
    if escrow.get('format') != FORMAT or escrow.get('kdf') != 'scrypt':
        raise EscrowError('ESCROW_FORMAT_UNKNOWN')
    params = escrow['params']
    if set(params) != {'n', 'r', 'p'} or params['n'] < 2 ** 14:
        raise EscrowError('ESCROW_PARAMS_INVALID')
    decode = base64.b64decode
    try:
        key = AESGCM(_kek(passphrase, decode(escrow['salt']), params)).decrypt(
            decode(escrow['nonce']), decode(escrow['ciphertext']), AAD)
    except InvalidTag:
        raise EscrowError('PASSPHRASE_WRONG_OR_ESCROW_DAMAGED') from None
    if not hmac.compare_digest(fingerprint(key), escrow['fingerprint']):
        raise EscrowError('ESCROW_FINGERPRINT_MISMATCH')
    return key


def _settings():
    return json.loads((DATA / 'full-backup.json').read_text())


def escrow_paths(settings):
    return [Path(settings[name]) / NAME for name in ('primary', 'mirror')]


def _write(path, escrow):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(escrow, indent=2) + '\n')
    os.replace(temporary, path)


def create(passphrase, settings=None):
    settings = settings or _settings()
    key = load_secret(settings['key'])
    escrow = wrap(key, passphrase)
    paths = escrow_paths(settings)
    for path in paths:
        _write(path, escrow)
    # Read back every copy before telling the operator it is safe.
    for path in paths:
        if unwrap(json.loads(path.read_text()), passphrase) != key:
            raise EscrowError('ESCROW_VERIFY_FAILED')
    return {'status': 'ok', 'files': [str(p) for p in paths], 'fingerprint': escrow['fingerprint']}


def check(passphrase, settings=None, file=None):
    settings = settings or _settings()
    paths = [Path(file)] if file else [p for p in escrow_paths(settings) if p.exists()]
    if not paths:
        raise EscrowError('ESCROW_MISSING')
    key = load_secret(settings['key'])
    for path in paths:
        if unwrap(json.loads(path.read_text()), passphrase) != key:
            raise EscrowError('ESCROW_DIFFERENT_KEY')
    return {'status': 'ok', 'files': [str(p) for p in paths], 'fingerprint': fingerprint(key)}


def restore(file, passphrase, settings=None):
    """Re-protect the escrowed key with DPAPI for this account; never overwrites a different key."""
    settings = settings or _settings()
    key = unwrap(json.loads(Path(file).read_text()), passphrase)
    target = Path(settings['key'])
    if target.exists():
        if load_secret(target) == key:
            return {'status': 'already_installed', 'key': str(target), 'fingerprint': fingerprint(key)}
        raise EscrowError('DIFFERENT_BACKUP_KEY_INSTALLED')
    save_secret(target, key)
    if load_secret(target) != key:
        raise EscrowError('RESTORE_VERIFY_FAILED')
    return {'status': 'ok', 'key': str(target), 'fingerprint': fingerprint(key)}


def _ask(prompt):
    return os.environ.get(ENV) or getpass.getpass(prompt)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['create', 'check', 'restore'])
    parser.add_argument('--file', type=Path)
    parser.add_argument('--own-passphrase', action='store_true', help='type your own instead of generating one')
    args = parser.parse_args(argv)
    try:
        if args.action == 'create':
            if os.environ.get(ENV):
                passphrase = os.environ[ENV]
            elif args.own_passphrase:
                passphrase = getpass.getpass('Passphrase mới (>= 20 ký tự): ')
                _normalize(passphrase)
                if getpass.getpass('Nhập lại: ') != passphrase:
                    raise EscrowError('PASSPHRASE_CONFIRM_MISMATCH')
            else:
                passphrase = generate_passphrase()
                print('\nPASSPHRASE (chỉ hiện một lần, chép vào trình quản lý mật khẩu và giấy):\n')
                print('    ' + passphrase + '\n')
                if _normalize(getpass.getpass('Gõ lại passphrase để xác nhận đã lưu: ')) != _normalize(passphrase):
                    raise EscrowError('PASSPHRASE_CONFIRM_MISMATCH')
            result = create(passphrase)
        elif args.action == 'check':
            result = check(_ask('Passphrase: '), file=args.file)
        else:
            if not args.file:
                parser.error('restore requires --file')
            result = restore(args.file, _ask('Passphrase: '))
    except EscrowError as error:
        print(json.dumps({'status': 'error', 'code': str(error)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
