"""Password-command adapter for the locally registered ReleasePass pgAdmin server."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from psycopg.conninfo import conninfo_to_dict
from releasepass.database_crypto import load_secret


if __name__ == '__main__':
    config = json.loads((ROOT / 'data/database.json').read_text(encoding='utf-8'))
    connection = conninfo_to_dict(load_secret(config['connection_secret']).decode('utf-8'))
    # pgAdmin captures stdout in memory. The command and its configuration contain no password.
    sys.stdout.write(connection['password'])
