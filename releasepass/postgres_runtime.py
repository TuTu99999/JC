"""Manage a dedicated, localhost-only PostgreSQL cluster for the ReleasePass demo."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from .database_crypto import load_secret, save_secret


ROOT = Path(__file__).resolve().parents[1]


def run_tool(arguments, *, env=None):
    result = subprocess.run([str(value) for value in arguments],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=env, timeout=90,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode:
        # Server diagnostics are in postgres.log. Connection strings contain secrets.
        raise RuntimeError('POSTGRES_TOOL_FAILED: ' + Path(arguments[0]).name)
    return result


def prepare(data_dir=ROOT / 'data', bin_dir=Path('E:/PostgreSQL/bin'), port=55432):
    data_dir, bin_dir = Path(data_dir).resolve(), Path(bin_dir).resolve()
    directory = data_dir / 'postgres'
    directory.mkdir(parents=True, exist_ok=True)
    runtime_path = directory / 'runtime.json'
    if runtime_path.exists():
        return json.loads(runtime_path.read_text(encoding='utf-8'))
    for name in ('initdb.exe', 'pg_ctl.exe', 'pg_dump.exe', 'pg_restore.exe'):
        if not (bin_dir / name).is_file():
            raise RuntimeError('POSTGRES_BINARIES_MISSING')
    cluster = directory / 'cluster'
    if not (cluster / 'PG_VERSION').exists():
        with socket.socket() as probe:
            if probe.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError('POSTGRES_PORT_IN_USE')
    admin_secret = directory / 'admin.dpapi'
    candidate = directory / 'database.json'
    # A failed setup is resumable with the original, protected admin password.
    if admin_secret.exists():
        admin_dsn = load_secret(admin_secret).decode('utf-8')
    else:
        password = secrets.token_urlsafe(36)
        admin_dsn = make_conninfo(host='127.0.0.1', port=port, dbname='postgres',
                                 user='rp_cluster_admin', password=password)
        save_secret(admin_secret, admin_dsn.encode('utf-8'))
    if not (cluster / 'PG_VERSION').exists():
        from psycopg.conninfo import conninfo_to_dict
        password_file = directory / 'init-password.tmp'
        try:
            password_file.write_text(conninfo_to_dict(admin_dsn)['password'], encoding='utf-8')
            run_tool([bin_dir / 'initdb.exe', '-D', cluster, '-U', 'rp_cluster_admin',
                      '--pwfile', password_file, '--auth-local=scram-sha-256',
                      '--auth-host=scram-sha-256', '--encoding=UTF8', '--locale=C'])
        finally:
            password_file.unlink(missing_ok=True)
        with (cluster / 'postgresql.conf').open('a', encoding='utf-8') as output:
            output.write(f"\nlisten_addresses = '127.0.0.1'\nport = {port}\n"
                         "password_encryption = 'scram-sha-256'\n"
                         "log_statement = 'none'\nlog_min_error_statement = 'panic'\n"
                         "max_connections = 40\nshared_buffers = '64MB'\n")
    runtime = {'bin_dir': str(bin_dir), 'cluster': str(cluster), 'port': port,
               'admin_secret': str(admin_secret), 'config': str(candidate)}
    start(runtime)
    connection_secret = directory / 'connection.dpapi'
    if connection_secret.exists():
        from psycopg.conninfo import conninfo_to_dict
        application_password = conninfo_to_dict(load_secret(connection_secret).decode())['password']
    else:
        application_password = secrets.token_urlsafe(36)
        save_secret(connection_secret, make_conninfo(host='127.0.0.1', port=port,
                    dbname='releasepass', user='releasepass', password=application_password).encode('utf-8'))
    with psycopg.connect(admin_dsn, autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_roles WHERE rolname='releasepass'").fetchone():
            db.execute(sql.SQL('CREATE ROLE releasepass LOGIN PASSWORD {} NOSUPERUSER NOCREATEDB NOCREATEROLE')
                       .format(sql.Literal(application_password)))
        if not db.execute("SELECT 1 FROM pg_database WHERE datname='releasepass'").fetchone():
            db.execute('CREATE DATABASE releasepass OWNER releasepass')
    key_path = directory / 'database-key.dpapi'
    if not key_path.exists():
        save_secret(key_path, secrets.token_bytes(32))
    configuration = {'provider': 'postgresql', 'schema': 'releasepass',
                     'connection_secret': str(connection_secret), 'encryption_key': str(key_path),
                     'field_encryption': 'AES-256-GCM', 'runtime': str(runtime_path)}
    candidate.write_text(json.dumps(configuration, indent=2), encoding='utf-8')
    runtime_path.write_text(json.dumps(runtime, indent=2), encoding='utf-8')
    return runtime


def start(runtime):
    bin_dir, cluster = Path(runtime['bin_dir']), Path(runtime['cluster'])
    checked = subprocess.run([str(bin_dir / 'pg_ctl.exe'), '-D', str(cluster), 'status'],
                             capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if checked.returncode:
        run_tool([bin_dir / 'pg_ctl.exe', '-D', cluster, '-l', cluster.parent / 'postgres.log',
                  '-w', '-t', '30', 'start'])
    return {'running': True, 'port': runtime['port'], 'provider': 'PostgreSQL'}


def ensure_configured(data_dir):
    config_path = Path(data_dir) / 'database.json'
    if not config_path.exists():
        return
    config = json.loads(config_path.read_text(encoding='utf-8'))
    if config.get('runtime'):
        runtime = json.loads(Path(config['runtime']).read_text(encoding='utf-8'))
        start(runtime)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'start', 'status', 'stop'])
    args = parser.parse_args()
    if args.action == 'prepare':
        runtime = prepare()
        print(json.dumps({'prepared': True, 'port': runtime['port'], 'provider': 'PostgreSQL'}))
        return
    runtime = json.loads((ROOT / 'data/postgres/runtime.json').read_text(encoding='utf-8'))
    if args.action == 'start':
        print(json.dumps(start(runtime)))
    elif args.action == 'stop':
        run_tool([Path(runtime['bin_dir']) / 'pg_ctl.exe', '-D', runtime['cluster'], '-m', 'fast', '-w', 'stop'])
        print(json.dumps({'running': False}))
    else:
        result = subprocess.run([str(Path(runtime['bin_dir']) / 'pg_ctl.exe'), '-D', runtime['cluster'], 'status'],
                                capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        print(json.dumps({'running': result.returncode == 0, 'port': runtime['port'], 'provider': 'PostgreSQL'}))


if __name__ == '__main__':
    main()
