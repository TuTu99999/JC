"""Database integration regressions for encrypted PostgreSQL storage."""
import json

import psycopg
import pytest
from psycopg import sql

from releasepass.database_crypto import DatabaseCipher, DataProtectionError
from .test_releases import prepared, submitted, idem


def postgres_store(api):
    store = api[1].state.store
    if store.dialect != 'postgresql':
        pytest.skip('Run with --postgres-config to test the real PostgreSQL server')
    return store


def test_encrypted_requests_and_idempotency_preserve_api_contract(prepared):
    api, _, draft, _, _ = prepared
    store = postgres_store(api)
    client, _, _, tokens = api
    headers = idem(tokens['developer'])
    body = draft | {'reason': 'Private release description Phạm Khắc Tú'}
    response = client.post('/release-requests', headers=headers, json=body)
    assert response.status_code == 201, response.text
    assert response.json()['reason'] == body['reason']
    assert client.post('/release-requests', headers=headers, json=body).json() == response.json()
    with psycopg.connect(store.dsn) as raw:
        reason = raw.execute(sql.SQL('SELECT reason FROM {}.release_requests WHERE id=%s')
                             .format(sql.Identifier(store.schema)), (response.json()['id'],)).fetchone()[0]
        assert reason.startswith('rpe1:') and body['reason'] not in reason
        cached = raw.execute(sql.SQL('SELECT response FROM {}.api_idempotency')
                             .format(sql.Identifier(store.schema))).fetchall()
        assert cached and all(row[0].startswith('rpe1:') for row in cached)


def test_audit_encryption_binds_event_identity(api):
    store = postgres_store(api)
    with store.connect(write=True) as db:
        store.audit(db, None, 'TEST_SECRET', 'entity-a', {'private': 'Hidden audit content'}, 'correlation-a')
        store.audit(db, None, 'TEST_SECRET', 'entity-b', {'private': 'Other content'}, 'correlation-b')
    with store.connect() as db:
        row = db.execute("SELECT * FROM audit WHERE correlation_id='correlation-a'").fetchone()
        assert json.loads(row['details'])['private'] == 'Hidden audit content'
    with psycopg.connect(store.dsn) as raw:
        table = sql.Identifier(store.schema, 'audit')
        encrypted = raw.execute(sql.SQL("SELECT details FROM {} WHERE correlation_id='correlation-a'")
                                .format(table)).fetchone()[0]
        assert encrypted.startswith('rpe1:') and 'Hidden audit content' not in encrypted
        raw.execute(sql.SQL("UPDATE {} SET details=%s WHERE correlation_id='correlation-b'")
                    .format(table), (encrypted,))
    with pytest.raises(DataProtectionError, match='DATABASE_CIPHERTEXT_INVALID'):
        with store.connect() as db:
            db.execute("SELECT * FROM audit WHERE correlation_id='correlation-b'").fetchone()


def test_profile_encryption_and_tamper_rejection(api):
    store = postgres_store(api)
    owner = api[2]['accounts']['approver']['id']
    profile = b'private-profile-bytes'
    with store.connect(write=True) as db:
        db.execute('INSERT INTO user_profiles VALUES(?,?,?)',
                   (owner, store.seal('user_profiles', 'profile', (owner,), profile), 123))
    with store.connect() as db:
        assert db.execute('SELECT * FROM user_profiles').fetchone()['profile'] == profile
    with psycopg.connect(store.dsn) as raw:
        table = sql.Identifier(store.schema, 'user_profiles')
        encrypted = bytes(raw.execute(sql.SQL('SELECT profile FROM {}').format(table)).fetchone()[0])
        assert encrypted.startswith(DatabaseCipher.BINARY_PREFIX) and profile not in encrypted
        corrupted = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
        raw.execute(sql.SQL('UPDATE {} SET profile=%s').format(table), (corrupted,))
    with pytest.raises(DataProtectionError, match='DATABASE_CIPHERTEXT_INVALID'):
        with store.connect() as db:
            db.execute('SELECT * FROM user_profiles').fetchone()


def test_missing_key_and_wrong_key_fail_closed(api, tmp_path):
    store = postgres_store(api)
    value = store.seal('release_requests', 'reason', ('request',), 'secret')
    wrong = DatabaseCipher(b'x' * 32, store.schema)
    with pytest.raises(DataProtectionError):
        wrong.decrypt('release_requests', 'reason', ('request',), value)
    with pytest.raises(DataProtectionError):
        store.cipher.decrypt('release_requests', 'reason', ('another-request',), value)
    from releasepass.store import Store
    with pytest.raises(DataProtectionError, match='LOCAL_SECRET_UNAVAILABLE'):
        Store(tmp_path / 'missing/releasepass.db', database_config=store.config | {
            'encryption_key': str(tmp_path / 'missing-key.dpapi')})


def test_cipher_uses_new_nonce_for_same_value(api):
    store = postgres_store(api)
    first = store.seal('release_requests', 'reason', ('request',), 'same')
    second = store.seal('release_requests', 'reason', ('request',), 'same')
    assert first != second
    assert store.cipher.decrypt('release_requests', 'reason', ('request',), first) == 'same'


def test_postgres_write_rollback_preserves_data(api):
    store = postgres_store(api)
    with pytest.raises(ValueError, match='injected failure'):
        with store.connect(write=True) as db:
            db.execute('INSERT INTO projects VALUES(?,?)', ('rolled-back', 'Rolled back'))
            raise ValueError('injected failure')
    with store.connect() as db:
        assert db.execute('SELECT * FROM projects WHERE id=?', ('rolled-back',)).fetchone() is None


def test_sqlite_migration_preserves_values_and_rejects_changed_target(tmp_path, request):
    config_file = request.config.getoption('--postgres-config')
    if not config_file:
        pytest.skip('Run with --postgres-config')
    import sqlite3
    from releasepass.store import Store
    from releasepass.database_migration import migrate
    config = json.loads((tmp_path / 'database.json').read_text(encoding='utf-8'))
    source_path = tmp_path / 'legacy.db'
    legacy = Store(source_path)
    with legacy.connect(write=True) as db:
        db.execute('INSERT INTO users VALUES(?,?,?,?,?)', ('user', 'legacy', 'hash', 1, 0))
        db.execute('INSERT INTO user_profiles VALUES(?,?,?)', ('user', b'legacy secret profile', 123))
        legacy.audit(db, 'user', 'MIGRATION_TEST', 'user', {'secret': 'legacy audit'}, 'test-migration')
    report = migrate(source_path, config)
    assert report['all_rows_verified'] and report['tables']['users']['rows'] == 1
    target = Store(tmp_path / 'target.db', database_config=config)
    with target.connect() as db:
        assert db.execute('SELECT * FROM user_profiles').fetchone()['profile'] == b'legacy secret profile'
    # Retry is read/compare only when the destination already matches.
    assert migrate(source_path, config)['tables'] == report['tables']
    with sqlite3.connect(source_path) as db:
        db.execute("UPDATE user_profiles SET profile=?", (b'changed after migration',))
    with pytest.raises(RuntimeError, match='DATABASE_MIGRATION_CONTENT_MISMATCH'):
        migrate(source_path, config)
    with target.connect() as db:
        assert db.execute('SELECT * FROM user_profiles').fetchone()['profile'] == b'legacy secret profile'
