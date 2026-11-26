import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from releasepass.bootstrap import bootstrap
from releasepass.backend import create_app


def pytest_addoption(parser):
    parser.addoption('--postgres-config', help='Protected local PostgreSQL configuration for isolated integration schemas')


@pytest.fixture(autouse=True)
def legacy_native_card(request,monkeypatch):
    # Older protocol tests retain V2 fixtures; never point a V2 test at the live V3 CAP.
    if request.module.__name__.split('.')[-1].startswith(('test_card_v3','test_v3')):
        return
    import releasepass.oracle_runtime as runtime
    legacy=Path(__file__).resolve().parents[1]/'build/card-v2/releasepass/card/javacard/card.cap'
    if legacy.exists():monkeypatch.setattr(runtime,'CAP',legacy)


@pytest.fixture(autouse=True)
def isolated_postgres(request, tmp_path):
    config_file = request.config.getoption('--postgres-config')
    if not config_file:
        yield
        return
    import uuid
    import psycopg
    from psycopg import sql
    from releasepass.database_crypto import load_secret
    config = json.loads(Path(config_file).read_text(encoding='utf-8'))
    config['schema'] = 'test_' + uuid.uuid4().hex
    (tmp_path / 'database.json').write_text(json.dumps(config), encoding='utf-8')
    yield
    with psycopg.connect(load_secret(config['connection_secret']).decode('utf-8')) as connection:
        connection.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(config['schema'])))

@pytest.fixture
def api(tmp_path):
    bootstrap(tmp_path)
    app=create_app(tmp_path)
    credentials=json.loads((tmp_path/'demo-credentials.json').read_text())
    with TestClient(app) as client:
        tokens={}
        for name,account in credentials['accounts'].items():
            r=client.post('/auth/login',json={'username':name,'password':account['password']})
            assert r.status_code==200
            tokens[name]={'Authorization':'Bearer '+r.json()['access_token']}
        yield client,app,credentials,tokens
