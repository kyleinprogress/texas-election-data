import json

import pytest

from txelections import cli


@pytest.mark.parametrize('delay', [1.0, 2.5, 0.0])
def test_download_paces_network_requests_and_skips_cached(tmp_path, monkeypatch, delay):
    resources = [
        {'id': name, 'name': name, 'url': f'https://example.test/{name}'}
        for name in ('cached', 'failed', 'success')
    ]
    folder = tmp_path / 'raw' / '2024_general'
    folder.mkdir(parents=True)
    (folder / 'cached.raw').write_bytes(b'cached data')
    events = []

    class Response:
        headers = {'Content-Type': 'text/csv'}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, size):
            yield b'new data'

    class Session:
        def get(self, url, **kwargs):
            events.append(('get', url))
            if url.endswith('/failed'):
                raise cli.requests.exceptions.RetryError('too many 500 error responses')
            return Response()

    monkeypatch.setattr(cli, 'session', Session)
    monkeypatch.setattr(cli, 'discover', lambda *args: {'resources': resources})
    monkeypatch.setattr(cli.time, 'sleep', lambda seconds: events.append(('sleep', seconds)))
    with pytest.raises(RuntimeError, match='1 downloads failed'):
        cli.download(tmp_path, '2024_general', delay=delay)

    expected = []
    for name in ('failed', 'success'):
        if delay:
            expected.append(('sleep', delay))
        expected.append(('get', f'https://example.test/{name}'))
    assert events == expected
    manifest = json.loads((folder / 'manifest.json').read_text())
    assert [r['id'] for r in manifest['resources']] == ['cached', 'success']
    assert manifest['failures'][0]['id'] == 'failed'
