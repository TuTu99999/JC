from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.open_android import adb, no_active_jobs, release_previous_session


def test_adb_private_import_sends_secrets_through_stdin_only():
    data = b'{"tokens":{"approver":"sensitive-demo-token"},"pin":"123456"}'
    with patch('scripts.open_android.subprocess.run') as run:
        run.return_value.returncode = 0
        adb('emulator-5554', 'shell', 'run-as', 'com.releasepass.demo', 'sh', '-c',
            '"cat > files/launch.json"', input_bytes=data)
    arguments, options = run.call_args
    assert 'sensitive-demo-token' not in ' '.join(arguments[0])
    assert '123456' not in ' '.join(arguments[0])
    assert options['input'] == data
    assert Path(options['env']['ANDROID_USER_HOME']).is_absolute()


@pytest.mark.parametrize('status', ['PREPARED', 'STARTED', 'UNKNOWN'])
def test_android_launcher_refuses_to_restart_an_active_deployment(status):
    with patch('scripts.open_android.httpx.Client') as client:
        client.return_value.__enter__.return_value.get.return_value.json.return_value = {
            'deployments': [{'status': status}],
        }
        with pytest.raises(RuntimeError, match='Reconcile'):
            no_active_jobs({'project_id': 'fixture-project', 'tokens': {'auditor': 'fixture-token'}})


def test_reopening_android_releases_only_its_previous_token_lease():
    import json
    from types import SimpleNamespace
    config = {'tokens': {'approver': 'previous-native-login', 'operator': 'old-operator'}, 'pairing': 'fixture-pairing'}
    with patch('scripts.open_android.adb') as command, patch('scripts.open_android.httpx.Client') as client:
        command.side_effect = [SimpleNamespace(returncode=0), SimpleNamespace(returncode=0, stdout=json.dumps(config).encode())]
        release_previous_session('emulator-5554')
        post = client.return_value.__enter__.return_value.post
        assert post.call_args_list[0].args[0] == 'http://127.0.0.1:8765/disconnect'
        assert post.call_args_list[0].kwargs['headers']['Authorization'] == 'Bearer previous-native-login'
        assert len(post.call_args_list) == 3
