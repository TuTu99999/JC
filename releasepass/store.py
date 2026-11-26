import contextlib
import hashlib
import hmac
import json
import re
from pathlib import Path
import secrets
import sqlite3
import time

SCHEMA = '''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,is_admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memberships(user_id TEXT REFERENCES users(id),project_id TEXT REFERENCES projects(id),role TEXT CHECK(role IN ('DEVELOPER','APPROVER','OPERATOR','AUDITOR')),PRIMARY KEY(user_id,project_id,role));
CREATE TABLE IF NOT EXISTS login_tokens(digest TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS login_failures(username TEXT PRIMARY KEY,failures INTEGER NOT NULL,until_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS enrollments(id TEXT PRIMARY KEY,card_id TEXT UNIQUE NOT NULL,user_id TEXT REFERENCES users(id),key_version INTEGER NOT NULL,ticket BLOB NOT NULL,expires_at INTEGER NOT NULL,status TEXT NOT NULL,created_by TEXT REFERENCES users(id));
CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),key_version INTEGER NOT NULL,public_key BLOB NOT NULL UNIQUE,fingerprint TEXT NOT NULL,status TEXT CHECK(status IN ('ACTIVE','REVOKED')),issued_at INTEGER NOT NULL,revoked_at INTEGER,reason TEXT,UNIQUE(user_id,key_version));
CREATE UNIQUE INDEX IF NOT EXISTS one_active_card ON cards(user_id) WHERE status='ACTIVE';
CREATE TABLE IF NOT EXISTS auth_challenges(id TEXT PRIMARY KEY,card_id TEXT REFERENCES cards(id),user_id TEXT REFERENCES users(id),login_digest TEXT NOT NULL,ticket BLOB NOT NULL,expires_at INTEGER NOT NULL,status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS card_sessions(digest TEXT PRIMARY KEY,card_id TEXT REFERENCES cards(id),user_id TEXT REFERENCES users(id),login_digest TEXT NOT NULL,expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor_id TEXT,action TEXT NOT NULL,entity_id TEXT,details TEXT NOT NULL,created_at INTEGER NOT NULL,correlation_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_profiles(user_id TEXT PRIMARY KEY REFERENCES users(id),profile BLOB NOT NULL,updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS card_receipt_archive(card_id TEXT NOT NULL REFERENCES cards(id),sign_counter TEXT NOT NULL,receipt BLOB NOT NULL,archived_at INTEGER NOT NULL,PRIMARY KEY(card_id,sign_counter));
CREATE TABLE IF NOT EXISTS card_quota_states(card_id TEXT PRIMARY KEY REFERENCES cards(id),state BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS card_quota_grants(id TEXT PRIMARY KEY,card_id TEXT NOT NULL REFERENCES cards(id),admin_id TEXT NOT NULL REFERENCES users(id),status TEXT NOT NULL,details BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS card_quota_transactions(card_id TEXT NOT NULL REFERENCES cards(id),sign_counter TEXT NOT NULL,operation_id TEXT NOT NULL,kind TEXT NOT NULL,receipt BLOB NOT NULL,created_at INTEGER NOT NULL,PRIMARY KEY(card_id,sign_counter),UNIQUE(card_id,operation_id));
CREATE TABLE IF NOT EXISTS apk_policies(project_id TEXT PRIMARY KEY REFERENCES projects(id),package_name TEXT NOT NULL,certificate_sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS environments(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY,environment_id TEXT NOT NULL REFERENCES environments(id),serial TEXT NOT NULL UNIQUE,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),sha256 TEXT NOT NULL,storage_key TEXT NOT NULL,size INTEGER NOT NULL,package_name TEXT NOT NULL,version_name TEXT NOT NULL,version_code INTEGER NOT NULL,certificate_sha256 TEXT NOT NULL,created_by TEXT NOT NULL REFERENCES users(id),created_at INTEGER NOT NULL,UNIQUE(project_id,sha256));
CREATE TABLE IF NOT EXISTS release_requests(id TEXT PRIMARY KEY,release_id TEXT NOT NULL UNIQUE,project_id TEXT NOT NULL REFERENCES projects(id),revision INTEGER NOT NULL,artifact_id TEXT NOT NULL REFERENCES artifacts(id),environment_id TEXT NOT NULL REFERENCES environments(id),device_id TEXT NOT NULL REFERENCES devices(id),requester_id TEXT NOT NULL REFERENCES users(id),approver_id TEXT NOT NULL REFERENCES users(id),reason TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('DRAFT','PENDING_APPROVAL','APPROVED','REJECTED','WITHDRAWN')),created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS decision_challenges(id TEXT PRIMARY KEY,approval_id TEXT UNIQUE NOT NULL,request_id TEXT NOT NULL REFERENCES release_requests(id),revision INTEGER NOT NULL,card_id TEXT NOT NULL REFERENCES cards(id),login_digest TEXT NOT NULL,descriptor BLOB NOT NULL,descriptor_hash TEXT NOT NULL,ticket BLOB NOT NULL,backend_signature BLOB NOT NULL,expires_at INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('PENDING','COMPLETED','INVALIDATED')));
CREATE TABLE IF NOT EXISTS card_signing_counters(card_id TEXT PRIMARY KEY REFERENCES cards(id),last_counter BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY,challenge_id TEXT NOT NULL UNIQUE REFERENCES decision_challenges(id),request_id TEXT NOT NULL REFERENCES release_requests(id),revision INTEGER NOT NULL,descriptor BLOB NOT NULL,signing_input BLOB NOT NULL,signature BLOB NOT NULL,card_id TEXT NOT NULL REFERENCES cards(id),key_version INTEGER NOT NULL,sign_counter BLOB NOT NULL,received_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('ISSUED','CONSUMED','REVOKED','EXPIRED')),UNIQUE(card_id,sign_counter));
CREATE TABLE IF NOT EXISTS api_idempotency(user_id TEXT NOT NULL REFERENCES users(id),operation TEXT NOT NULL,key TEXT NOT NULL,fingerprint TEXT NOT NULL,response TEXT NOT NULL,PRIMARY KEY(user_id,operation,key));
CREATE TABLE IF NOT EXISTS runners(id TEXT PRIMARY KEY,name TEXT NOT NULL,token_digest TEXT UNIQUE NOT NULL,active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS deployments(id TEXT PRIMARY KEY,approval_id TEXT NOT NULL UNIQUE REFERENCES approvals(id),request_id TEXT NOT NULL REFERENCES release_requests(id),device_id TEXT NOT NULL REFERENCES devices(id),runner_id TEXT NOT NULL REFERENCES runners(id),operator_id TEXT NOT NULL REFERENCES users(id),status TEXT NOT NULL CHECK(status IN ('PREPARED','STARTED','SUCCEEDED','FAILED','UNKNOWN','CANCELLED')),prepared_at INTEGER NOT NULL,prepare_expires_at INTEGER NOT NULL,started_at INTEGER,finished_at INTEGER,observed_hash TEXT,observed_version TEXT,detail TEXT,expected_current_id TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_device_job ON deployments(device_id) WHERE status IN ('PREPARED','STARTED','UNKNOWN');
CREATE TABLE IF NOT EXISTS device_state(device_id TEXT PRIMARY KEY REFERENCES devices(id),deployment_id TEXT NOT NULL REFERENCES deployments(id));
CREATE TABLE IF NOT EXISTS revocations(id TEXT PRIMARY KEY,challenge_id TEXT NOT NULL UNIQUE REFERENCES decision_challenges(id),approval_id TEXT NOT NULL REFERENCES approvals(id),card_id TEXT NOT NULL REFERENCES cards(id),descriptor BLOB NOT NULL,signing_input BLOB NOT NULL,signature BLOB NOT NULL,sign_counter BLOB NOT NULL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS rejected_signatures(challenge_id TEXT NOT NULL REFERENCES decision_challenges(id),sign_counter BLOB NOT NULL,signing_input BLOB NOT NULL,signature BLOB NOT NULL,received_at INTEGER NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(challenge_id,signature));
'''

def now(): return int(time.time())
def token_digest(token): return hashlib.sha256(token.encode()).hexdigest()
def password_hash(password):
    salt = secrets.token_bytes(16)
    value = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    return salt.hex() + ':' + value.hex()
def password_matches(password, encoded):
    salt, expected = encoded.split(':')
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual, bytes.fromhex(expected))

class Store:
    def __init__(self, path, database_config=None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        config_path = self.path.parent / 'database.json'
        self.config = database_config
        if self.config is None and self.path.name == 'releasepass.db' and config_path.exists():
            self.config = json.loads(config_path.read_text(encoding='utf-8'))
        if self.config is None and self.path.name == 'releasepass.db' and (self.path.parent / 'postgres-required').exists():
            raise RuntimeError('POSTGRES_CONFIGURATION_REQUIRED')
        self.dialect = 'postgresql' if self.config is not None else 'sqlite'
        self.cipher = None
        if self.config is not None:
            from .database_crypto import DatabaseCipher, load_secret
            if self.config.get('provider') != 'postgresql' or self.config.get('field_encryption') != 'AES-256-GCM':
                raise RuntimeError('DATABASE_CONFIGURATION_INVALID')
            self.schema = self.config['schema']
            if not re.fullmatch(r'[a-z][a-z0-9_]{0,62}', self.schema):
                raise RuntimeError('DATABASE_SCHEMA_INVALID')
            self.dsn = load_secret(self.config['connection_secret']).decode('utf-8')
            self.cipher = DatabaseCipher(load_secret(self.config['encryption_key']), self.schema)
            from .database_backup import guard_schema_upgrade
            guard_schema_upgrade(self.config)
        with self.connect(write=True) as db:
            db.executescript(SCHEMA)
            columns=self._columns(db, 'release_requests')
            for name,definition in [('action','INTEGER NOT NULL DEFAULT 1'),('from_deployment_id','TEXT')]:
                if name not in columns:db.execute('ALTER TABLE release_requests ADD COLUMN '+name+' '+definition)
            if 'runner_id' not in self._columns(db, 'devices'):
                db.execute('ALTER TABLE devices ADD COLUMN runner_id TEXT REFERENCES runners(id)')
            # Existing cards receive a deterministic deadline from their original issue time.
            # Reopening the database must never extend an existing key lifetime.
            from .card_keys import DAY, DEFAULT_VALIDITY_DAYS
            card_columns = self._columns(db, 'cards')
            if 'key_expires_at' not in card_columns:
                db.execute('ALTER TABLE cards ADD COLUMN key_expires_at INTEGER NOT NULL DEFAULT 0')
                db.execute('UPDATE cards SET key_expires_at=issued_at+?', (DEFAULT_VALIDITY_DAYS * DAY,))
            if 'key_expired_at' not in card_columns:
                db.execute('ALTER TABLE cards ADD COLUMN key_expired_at INTEGER')
            if 'key_validity_days' not in self._columns(db, 'enrollments'):
                db.execute(f'ALTER TABLE enrollments ADD COLUMN key_validity_days INTEGER NOT NULL DEFAULT {DEFAULT_VALIDITY_DAYS}')
            db.execute('CREATE INDEX IF NOT EXISTS cards_key_expiry ON cards(status,key_expires_at)')
            if 'key_activated_at' not in card_columns:
                db.execute('ALTER TABLE cards ADD COLUMN key_activated_at INTEGER NOT NULL DEFAULT 0')
                db.execute('UPDATE cards SET key_activated_at=issued_at')
            if 'key_validity_days' not in card_columns:
                db.execute(f'ALTER TABLE cards ADD COLUMN key_validity_days INTEGER NOT NULL DEFAULT {DEFAULT_VALIDITY_DAYS}')
                db.execute('UPDATE cards SET key_validity_days=MAX(1,MIN(365,(key_expires_at-issued_at)/86400))')
            db.execute('CREATE TABLE IF NOT EXISTS card_key_history(card_id TEXT NOT NULL REFERENCES cards(id),key_version INTEGER NOT NULL,public_key BLOB NOT NULL,fingerprint TEXT NOT NULL,activated_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,retired_at INTEGER,PRIMARY KEY(card_id,key_version))')
            db.execute('INSERT OR IGNORE INTO card_key_history SELECT id,key_version,public_key,fingerprint,key_activated_at,key_expires_at,NULL FROM cards')
            db.execute("CREATE TABLE IF NOT EXISTS key_rotations(id TEXT PRIMARY KEY,card_id TEXT NOT NULL REFERENCES cards(id),old_version INTEGER NOT NULL,new_version INTEGER NOT NULL,ticket BLOB NOT NULL,status TEXT NOT NULL CHECK(status IN ('PENDING','COMPLETED')),created_at INTEGER NOT NULL,completed_at INTEGER,public_key BLOB,old_signature BLOB,new_signature BLOB,UNIQUE(card_id,new_version))")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_pending_key_rotation ON key_rotations(card_id) WHERE status='PENDING'")
            pin_columns = self._columns(db, 'cards')
            pin_definitions = {
                'pin_validity_days': 'INTEGER NOT NULL DEFAULT 180',
                'pin_changed_at': 'INTEGER NOT NULL DEFAULT 0',
                'pin_expires_at': 'INTEGER NOT NULL DEFAULT 0',
                'pin_expired_at': 'INTEGER',
                'pin_generation': 'INTEGER NOT NULL DEFAULT 0',
            }
            for name, definition in pin_definitions.items():
                if name not in pin_columns:
                    db.execute('ALTER TABLE cards ADD COLUMN ' + name + ' ' + definition)
            if 'pin_changed_at' not in pin_columns:
                db.execute('UPDATE cards SET pin_changed_at=issued_at')
            if 'pin_expires_at' not in pin_columns:
                db.execute('UPDATE cards SET pin_expires_at=pin_changed_at+pin_validity_days*86400')
            if 'pin_validity_days' not in self._columns(db, 'enrollments'):
                db.execute('ALTER TABLE enrollments ADD COLUMN pin_validity_days INTEGER NOT NULL DEFAULT 180')
            db.execute("CREATE TABLE IF NOT EXISTS pin_state_challenges(id TEXT PRIMARY KEY,card_id TEXT NOT NULL REFERENCES cards(id),key_version INTEGER NOT NULL,login_digest TEXT NOT NULL,ticket BLOB NOT NULL,expires_at INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('PENDING','COMPLETED')),generation INTEGER,signature BLOB)")
        if self.config:
            from .database_backup import mark_schema_ready
            mark_schema_ready(self.config)

    def _columns(self, db, table):
        if self.config:
            return db.columns(table)
        return {row[1] for row in db.execute('PRAGMA table_info(' + table + ')')}

    def seal(self, table, column, identity, value):
        if self.cipher is None:
            return value
        return self.cipher.encrypt(table, column, identity, value)

    @contextlib.contextmanager
    def connect(self, write=False):
        if self.config:
            from psycopg import sql
            from .postgres import PostgresConnection, connect_postgres
            connection = connect_postgres(self.dsn, self.schema)
            try:
                if write:
                    # Preserve the serialized authorization transactions used by the
                    # SQLite implementation, including revoke/commit races.
                    lock_id = int.from_bytes(hashlib.sha256(
                        ('ReleasePass/write/' + self.schema).encode()).digest()[:8], 'big', signed=True)
                    connection.execute('SELECT pg_advisory_xact_lock(%s)', (lock_id,))
                    connection.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(self.schema)))
                else:
                    connection.execute('SET TRANSACTION READ ONLY')
                yield PostgresConnection(connection, self.schema, self.cipher)
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.close()
            return
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            if write: db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally: db.close()

    def audit(self, db, actor, action, entity, details, correlation):
        db.execute('INSERT INTO audit(actor_id,action,entity_id,details,created_at,correlation_id) VALUES(?,?,?,?,?,?)',
                   (actor, action, entity, self.seal('audit', 'details', (correlation, action, entity), json.dumps(details, ensure_ascii=False)), now(), correlation))
