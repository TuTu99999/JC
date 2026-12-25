import pytest
import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from releasepass.bridge import create_bridge
from .test_deployments import issue, register_and_prepare
from .test_releases import prepared


@pytest.mark.skip(reason='Giao thức cũ: vai trò Operator đã gộp vào Approver (còn 3 vai trò)')
def test_lab_runner_endpoint_enforces_pairing_operator_owner_and_runner_binding(prepared):
    (api, backend, credentials, tokens), _, _, _, _ = prepared
    job, runner, _ = register_and_prepare(prepared, issue(prepared))
    data_dir = backend.state.store.path.parent
    bridge = create_bridge(data_dir, backend_client=api)
    pairing = {'X-Bridge-Token': (data_dir / 'bridge-token.txt').read_text().strip()}
    configuration = data_dir / 'runner-config.json'
    endpoint = f"/deployments/{job['id']}/run"
    with TestClient(bridge) as local, patch('releasepass.runner.LocalRunner') as runner_class:
        assert local.post(endpoint, headers=tokens['operator']).status_code == 401
        for role in ('developer', 'approver', 'auditor', 'admin'):
            assert local.post(endpoint, headers=tokens[role] | pairing).status_code == 403
        operator = tokens['operator'] | pairing
        assert local.post(endpoint, headers=operator | {'Origin': 'https://untrusted.invalid'}).status_code == 403
        assert local.post(endpoint, headers=operator).status_code == 503
        configuration.write_text(json.dumps({'id': 'wrong-runner', 'token': 'fixture-only'}))
        assert local.post(endpoint, headers=operator).status_code == 409
        runner_class.assert_not_called()
        configuration.write_text(json.dumps({'id': runner['id'], 'token': 'fixture-only'}))
        runner_class.return_value.run.return_value = job
        allowed = local.post(endpoint, headers=operator)
        assert allowed.status_code == 200 and allowed.json()['id'] == job['id']
        runner_class.return_value.run.assert_called_once_with(job['id'])
        runner_class.return_value.close.assert_called_once()
        project = credentials['project_id']
        operator_id = credentials['accounts']['operator']['id']
        assert api.delete(f'/projects/{project}/members/{operator_id}/OPERATOR', headers=tokens['admin']).status_code == 200
        assert local.post(endpoint, headers=operator).status_code == 403
        runner_class.return_value.run.assert_called_once()


def test_lab_assets_are_served_with_same_security_headers_as_card_demo(api):
    client, _, _, _ = api
    for asset, marker in (('lab.html', 'ReleasePass'), ('lab.js', 'signing-challenges'), ('lab.css', 'body')):
        response = client.get('/demo/' + asset)
        assert response.status_code == 200 and marker in response.text
        assert 'no-store' in response.headers['cache-control']
        assert "default-src 'self'" in response.headers['content-security-policy']
        assert response.headers['referrer-policy'] == 'no-referrer'
