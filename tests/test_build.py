import hashlib
import json
import sys

import duckdb
import pytest

from txelections import cli


@pytest.fixture
def cached_package(tmp_path):
    folder = tmp_path / 'raw' / '2024_general'
    folder.mkdir(parents=True)
    payload = b'CNTYVTD,VTDKEY,AllredD_24G_U.S. Sen\n0010001,1,330\n'
    (folder / 'senate.raw').write_bytes(payload)
    cli.write_json(folder / 'manifest.json', {
        'resources': [{'id': 'senate', 'name': 'Senate', 'file': 'senate.raw',
                       'sha256': hashlib.sha256(payload).hexdigest()}],
        'failures': [{'id': 'judge', 'name': 'District Judge', 'error': 'HTTP 500'}],
    })
    return tmp_path


def test_partial_build_records_missing_downloads(cached_package):
    cli.build(cached_package, ['2024_general'], '2024-general', allow_incomplete=True)
    out = cached_package / 'processed'
    with duckdb.connect(str(out / 'elections.duckdb'), read_only=True) as db:
        assert db.sql('SELECT sum(votes) FROM results').fetchone() == (330,)
        assert db.sql('SELECT resource_id, stage FROM build_issues').fetchall() == [('judge', 'download')]
        assert db.execute('SELECT count(*) FROM read_parquet(?)', [str(out / 'results.parquet')]).fetchone() == (1,)
    assert json.loads((out / 'build_issues.json').read_text())[0]['resource_id'] == 'judge'


def test_strict_build_preserves_existing_database(cached_package):
    out = cached_package / 'processed'
    out.mkdir()
    (out / 'elections.duckdb').write_bytes(b'existing')
    with pytest.raises(ValueError, match='Incomplete downloads'):
        cli.build(cached_package, ['2024_general'], '2024-general')
    assert (out / 'elections.duckdb').read_bytes() == b'existing'


def test_partial_build_still_rejects_corrupt_data(cached_package):
    (cached_package / 'raw' / '2024_general' / 'senate.raw').write_bytes(b'corrupt')
    with pytest.raises(RuntimeError, match='Build incomplete'):
        cli.build(cached_package, ['2024_general'], '2024-general', allow_incomplete=True)
    assert not (cached_package / 'processed' / 'elections.duckdb').exists()


def test_sync_continues_after_download_failure(cached_package, monkeypatch):
    class Session:
        def get(self, *args, **kwargs):
            raise cli.requests.exceptions.HTTPError('HTTP 500')
    monkeypatch.setattr(cli, 'session', Session)
    monkeypatch.setattr(cli, 'discover', lambda *args: {'resources': [
        {'id': 'senate', 'name': 'Senate', 'url': 'https://example.test/senate'},
        {'id': 'judge', 'name': 'District Judge', 'url': 'https://example.test/judge'},
    ]})
    monkeypatch.setattr(sys, 'argv', ['txelections', '--data-dir', str(cached_package),
                                     'sync', '2024_general', '--delay', '0', '--allow-incomplete'])
    cli.main()
    with duckdb.connect(str(cached_package / 'processed' / 'elections.duckdb')) as db:
        assert db.sql('SELECT sum(votes) FROM results').fetchone() == (330,)
        assert db.sql('SELECT resource_id FROM build_issues').fetchall() == [('judge',)]


def test_build_preserves_text_vtd_identifiers(tmp_path):
    from pathlib import Path
    payload = (Path(__file__).parent / 'fixtures' / 'suffixed_vtds.csv').read_bytes()
    folder = tmp_path / 'raw' / '2024_general'
    folder.mkdir(parents=True)
    (folder / 'judge.raw').write_bytes(payload)
    cli.write_json(folder / 'manifest.json', {
        'resources': [{'id': 'judge', 'name': 'Judge', 'file': 'judge.raw',
                       'sha256': hashlib.sha256(payload).hexdigest()}],
        'failures': [],
    })
    cli.build(tmp_path, ['2024_general'], '2024-general')
    with duckdb.connect(str(tmp_path / 'processed' / 'elections.duckdb')) as db:
        assert db.sql('SELECT count(DISTINCT cntyvtd), sum(votes) FROM results').fetchone() == (12, 780)
        assert db.sql("SELECT cntyvtd FROM results WHERE cntyvtd LIKE '387%' ORDER BY cntyvtd").fetchall() == [('38702-1A',), ('38702-1B',)]


def test_status_distinguishes_cache_and_publication(cached_package, capsys):
    cli.status(cached_package, ['2024_general'])
    assert 'Published: absent' in capsys.readouterr().out

    cli.build(cached_package, ['2024_general'], '2024-general', allow_incomplete=True)
    cli.status(cached_package, ['2024_general'])
    output = capsys.readouterr().out
    assert 'Cache: 1 available, 1 failed' in output
    assert 'Published: 1/2 resources imported' in output
    assert 'District Judge: failed (HTTP 500)' in output

    database = cached_package / 'processed' / 'elections.duckdb'
    with duckdb.connect(str(database), read_only=True) as db:
        assert db.sql('SELECT status, row_count FROM import_manifest ORDER BY resource_id').fetchall() == [
            ('failed', 0), ('imported', 1),
        ]
