import json
from pathlib import Path

import duckdb
import pytest

from txelections import cli
from txelections.audit import audit


@pytest.fixture
def database(tmp_path):
    path = tmp_path/'processed'/'elections.duckdb'
    path.parent.mkdir()
    with duckdb.connect(str(path)) as db:
        # Drop fixture constraints so the auditor sees corrupt and duplicate input.
        db.execute(cli.SCHEMA)
        for table in ('turnout', 'results'):
            db.execute(f'CREATE TABLE {table}_fixture AS SELECT * FROM {table}')
            db.execute(f'DROP TABLE {table}')
            db.execute(f'ALTER TABLE {table}_fixture RENAME TO {table}')
        db.execute("""
            INSERT INTO turnout VALUES
            ('a','v','0010001',1,'t',100,60,NULL,NULL),
            ('b','v','0010002',1,'t',100,70,NULL,NULL);
            INSERT INTO results VALUES
            ('a','v','0010001',1,'r','Governor','ExampleD_24G_Gov','24G','Gov','Example','D',59),
            ('b','v','0010002',1,'r','Governor','ExampleD_24G_Gov','24G','Gov','Example','D',68);
            CREATE TABLE import_manifest (
                election_id VARCHAR, resource_id VARCHAR, resource_name VARCHAR,
                source_url VARCHAR, status VARCHAR, error_message VARCHAR,
                row_count BIGINT, checksum VARCHAR
            );
            INSERT INTO import_manifest VALUES
            ('a','t','Voter Data',NULL,'imported',NULL,1,NULL),
            ('a','r','Governor',NULL,'imported',NULL,1,NULL),
            ('b','t','Voter Data',NULL,'imported',NULL,1,NULL),
            ('b','r','Governor',NULL,'imported',NULL,1,NULL),
            ('b','m','County Sheriff',NULL,'failed','HTTP 500',0,NULL)
        """)
    return path


def test_read_only_audit(database, tmp_path):
    before = database.read_bytes()
    out = tmp_path/'report'
    assert audit(tmp_path, out, [], strict=True, include_reconciliation=True) == 0
    report = json.loads((out/'data-quality-report.json').read_text())
    assert database.read_bytes() == before
    assert [e['imported'] for e in report['elections']] == [2, 2]
    assert report['failed_resources'][0]['impact'] == 'local'
    assert report['geography'][0]['changed_key_mappings'] == 1
    assert {r['status'] for r in report['reconciliation']} == {'NOT_VERIFIED'}
    assert (out/'failed-resources.csv').exists()


def test_invalid_data_strict_exit(database, monkeypatch, tmp_path):
    with duckdb.connect(str(database)) as db:
        db.execute("""
            UPDATE turnout SET ballots=101 WHERE package='a';
            UPDATE results SET votes=-1,cntyvtd=NULL,source_column='broken' WHERE package='a';
            INSERT INTO results SELECT * FROM results WHERE package='a';
        """)
    out = tmp_path/'report'
    monkeypatch.setattr('sys.argv', ['txelections', '--data-dir', str(tmp_path),
                                     'audit', 'a', '--output', str(out), '--strict'])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1
    checks = {c['check']: c['status'] for c in json.loads((out/'data-quality-report.json').read_text())['checks']}
    assert checks['results.duplicate_key'] == 'FAIL'
    assert checks['results.invalid_count'] == 'FAIL'
    assert checks['results.missing_identifier'] == 'FAIL'
    assert checks['results.source_column'] == 'WARN'
    assert checks['turnout.over_registration'] == 'WARN'


@pytest.mark.parametrize('empty', [True, False])
def test_empty_or_missing_database(tmp_path, empty):
    if empty:
        path = tmp_path/'processed'/'elections.duckdb'
        path.parent.mkdir()
        duckdb.connect(str(path)).close()
    out = tmp_path/'report'
    assert audit(tmp_path, out, []) == 1
    assert (out/'data-quality-report.md').exists()


def test_provenance_mapped_reconciliation(database, tmp_path):
    out = tmp_path/'report'
    refs = out/'references'
    refs.mkdir(parents=True)
    (refs/'official-totals.csv').write_text(
        'election,metric,official,source_url,retrieved_at\n'
        'a,registered,100,https://example.test,2026-01-01\n'
        'a,candidate:r|ExampleD_24G_Gov,60,https://example.test,2026-01-01\n'
    )
    assert audit(tmp_path, out, ['a'], include_reconciliation=True) == 0
    rows = json.loads((out/'data-quality-report.json').read_text())['reconciliation']
    assert {r['metric']: r['status'] for r in rows}['registered'] == 'PASS'
    assert next(r for r in rows if r['metric'].startswith('candidate:'))['difference'] == 1


def test_raw_comparison_detects_changed_votes(database, tmp_path):
    import hashlib

    source = tmp_path/'raw'/'a'/'r.raw'
    source.parent.mkdir(parents=True)
    source.write_text('CNTYVTD,VTDKEY,ExampleD_24G_Gov\n10001,1,59\n')
    with duckdb.connect(str(database)) as db:
        db.execute("UPDATE import_manifest SET checksum=? WHERE election_id='a' AND resource_id='r'",
                   [hashlib.sha256(source.read_bytes()).hexdigest()])
        db.execute("ALTER TABLE import_manifest ADD COLUMN resource_type VARCHAR DEFAULT 'results'")
        db.execute("UPDATE results SET votes=60 WHERE package='a'")
    out = tmp_path/'report'
    assert audit(tmp_path, out, ['a'], strict=True, compare_raw=True) == 1
    rows = json.loads((out/'data-quality-report.json').read_text())['source_comparison']
    result = next(row for row in rows if row['resource_id'] == 'r')
    assert (result['status'], result['raw_only'], result['published_only']) == ('FAIL', 1, 1)
    assert next(row for row in rows if row['resource_id'] == 't')['status'] == 'NOT_VERIFIED'
