"""The local UI is static and never serves development credential files."""
def test_demo_assets_and_local_only_browser_policy(api):
    client, _, _, _ = api
    page = client.get('/demo/')
    assert page.status_code == 200
    assert 'Thẻ của bạn' in page.text
    assert page.headers['cache-control'] == 'no-store'
    assert page.headers['referrer-policy'] == 'no-referrer'
    assert "script-src 'self'" in page.headers['content-security-policy']
    assert "frame-ancestors 'none'" in page.headers['content-security-policy']
    for asset, content_type in [('app.js', 'javascript'), ('styles.css', 'text/css')]:
        response = client.get('/demo/' + asset)
        assert response.status_code == 200
        assert content_type in response.headers['content-type']
    for private_path in ['data/demo-card.json', 'data/demo-credentials.json', 'data/bridge-token.txt',
                         '..%2f..%2fdata%2fbackend-key.pem']:
        assert client.get('/demo/' + private_path).status_code == 404
    assert client.get('/health').json()['status'] == 'ok'
