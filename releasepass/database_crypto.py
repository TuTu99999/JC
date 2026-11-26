"""Authenticated encryption for database fields and Windows-protected local secrets."""
import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


PROTECTED_FIELDS = {
    'card_quota_states': {'state': ('card_id',)},
    'card_quota_grants': {'details': ('id',)},
    'card_quota_transactions': {'receipt': ('card_id','sign_counter')},
    'user_profiles': {'profile': ('user_id',)},
    'card_receipt_archive': {'receipt': ('card_id', 'sign_counter')},
    'release_requests': {'reason': ('id',)},
    'cards': {'reason': ('id',)},
    'audit': {'details': ('correlation_id', 'action', 'entity_id')},
    'api_idempotency': {'response': ('user_id', 'operation', 'key')},
    'deployments': {'detail': ('id',)},
}
SYSTEM_VALUES = {
    ('cards', 'reason'): {'REPLACED'},
    ('deployments', 'detail'): {
        'CARD_REVOKED', 'APPROVER_DISABLED', 'APPROVER_ROLE_REMOVED',
        'PREPARE_EXPIRED', 'APPROVAL_REVOKED', 'CARD_KEY_EXPIRED', 'PIN_CHANGE_REQUIRED',
    },
}


class DataProtectionError(RuntimeError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(value, decrypt=False):
    if os.name != 'nt':
        raise DataProtectionError('WINDOWS_DPAPI_REQUIRED')
    buffer = ctypes.create_string_buffer(value)
    source = _Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    destination = _Blob()
    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if decrypt:
        function = crypt32.CryptUnprotectData
        function.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    else:
        function = crypt32.CryptProtectData
        function.argtypes = [ctypes.POINTER(_Blob), wintypes.LPCWSTR, ctypes.c_void_p,
                             ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    function.restype = wintypes.BOOL
    # User-bound DPAPI, UI forbidden. Local-machine protection is deliberately omitted.
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(destination)):
        raise DataProtectionError('LOCAL_SECRET_UNAVAILABLE')
    try:
        return ctypes.string_at(destination.data, destination.length)
    finally:
        kernel32.LocalFree(destination.data)


def save_secret(path, value):
    path = Path(path)
    protected = _dpapi(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as output:
        output.write(protected)


def load_secret(path):
    try:
        return _dpapi(Path(path).read_bytes(), decrypt=True)
    except (OSError, DataProtectionError):
        raise DataProtectionError('LOCAL_SECRET_UNAVAILABLE') from None


class DatabaseCipher:
    TEXT_PREFIX = 'rpe1:'
    BINARY_PREFIX = b'RPE1\x00'

    def __init__(self, key, namespace):
        if len(key) != 32:
            raise DataProtectionError('DATABASE_KEY_INVALID')
        self.aes = AESGCM(key)
        self.namespace = namespace

    def _aad(self, table, column, identity):
        return json.dumps(['ReleasePass/database/v1', self.namespace, table, column,
                           list(identity)], separators=(',', ':'), ensure_ascii=False).encode('utf-8')

    def encrypt(self, table, column, identity, value):
        if value is None:
            return None
        binary = isinstance(value, (bytes, bytearray, memoryview))
        plaintext = bytes(value) if binary else value.encode('utf-8')
        nonce = secrets.token_bytes(12)
        payload = nonce + self.aes.encrypt(nonce, plaintext, self._aad(table, column, identity))
        if binary:
            return self.BINARY_PREFIX + payload
        return self.TEXT_PREFIX + base64.b64encode(payload).decode('ascii')

    def decrypt(self, table, column, identity, value):
        if value is None:
            return None
        if value in SYSTEM_VALUES.get((table, column), set()):
            return value
        try:
            binary = isinstance(value, (bytes, bytearray, memoryview))
            if binary:
                if not bytes(value).startswith(self.BINARY_PREFIX):
                    raise ValueError('Missing encryption envelope')
                payload = bytes(value)[len(self.BINARY_PREFIX):]
            else:
                if not value.startswith(self.TEXT_PREFIX):
                    raise ValueError('Missing encryption envelope')
                payload = base64.b64decode(value[len(self.TEXT_PREFIX):], validate=True)
            plaintext = self.aes.decrypt(payload[:12], payload[12:], self._aad(table, column, identity))
            return plaintext if binary else plaintext.decode('utf-8')
        except Exception:
            raise DataProtectionError('DATABASE_CIPHERTEXT_INVALID') from None
