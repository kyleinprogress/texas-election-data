import csv
import io
import json
import sys
from zipfile import ZipFile

import duckdb
import pytest

from txelections import cli, demographics as demo


def tlc_archive(path, keys=(2020, 2021), value='0'):
    stream = io.StringIO()
    fields = [*demo.IDS, *demo.TLC_LABELS]
    writer = csv.DictWriter(stream, fields)
    writer.writeheader()
    for key in keys:
        writer.writerow(dict.fromkeys(demo.TLC_LABELS, value) |
                        dict(CountyFIPS='109', County='Example', CNTY='109',
                             VTD='3-Mar', CNTYVTD=f'55{key}', VTDKEY=str(key)))
    with ZipFile(path, 'w') as archive:
        archive.writestr('VTDs_24PG_Pop.txt', stream.getvalue())


def pl_archive(path, duplicate=False):
    geo = ['PLST|TX|040|00|00|000|00|0000001|0400000US48|48|',
           'PLST|TX|050|00|00|000|00|0000002|0500000US48109|48109|']
    with ZipFile(path, 'w') as archive:
        archive.writestr('txgeo2020.pl', '\n'.join(geo))
        for segment, length in [(1, 149), (2, 152)]:
            records = []
            for recno in ('0000001', '0000002'):
                fields = ['PLST', 'TX', '000', f'{segment:02}', recno]+['0']*(length-5)
                fields[149:152] = ['2', '1', '1'] if segment == 2 else []
                records.append('|'.join(fields))
            archive.writestr(f'tx0000{segment}2020.pl',
                             '\n'.join(records + [records[0]] if duplicate else records))


def seed_cache(root, dataset, maker):
    cache = demo.cache_directory(root)
    folder = cache/('tlc' if dataset==demo.TLC else 'census')
    folder.mkdir(parents=True, exist_ok=True)
    staged = folder/'source.zip'
    maker(staged)
    checksum = demo.digest(staged)
    staged.rename(folder/f'{checksum}.zip')
    cli.write_json(demo.manifest_path(root, dataset), dict(
        dataset=dataset, sha256=checksum, publisher='Fixture', url='https://example.test',
        vintage=demo.VINTAGE if dataset==demo.TLC else '2020-census',
        observation_year=2020, observed_on='2020-04-01'))
    return folder/f'{checksum}.zip'


@pytest.fixture
def data(tmp_path, monkeypatch):
    seed_cache(tmp_path, demo.TLC, tlc_archive)
    seed_cache(tmp_path, demo.PL, pl_archive)
    path = tmp_path/'processed'/'geography'/'spatial.duckdb'
    path.parent.mkdir(parents=True)
    with duckdb.connect(str(path)) as db:
        db.execute('''CREATE SCHEMA geography;
            CREATE TABLE geography.vtd AS SELECT * FROM (VALUES
              (2020,'48109','03-3','552020','2024-general'),
              (2021,'48109','03-5','552021','2024-general')
            ) t(vtdkey,county_fips,vtd,source_cntyvtd,geography_vintage);
            CREATE TABLE geography.county AS SELECT '48109' AS county_fips,'2024-general' AS geography_vintage''')
    monkeypatch.setattr('txelections.spatial.spatial_connection',
                        lambda path, read_only: duckdb.connect(str(path), read_only=read_only))
    return tmp_path


def test_discovery_selects_exact_vintage(monkeypatch):
    monkeypatch.setattr(demo, 'discover', lambda *_: {'resources': [
        dict(name='VTDs22G_Pop.zip', url='older', id='old'),
        dict(name='VTDs_24PG_Pop.zip', url='selected', id='correct'),
    ]})
    assert demo.sources(None)[demo.TLC]['url'] == 'selected'


def test_cached_and_checksum(data, monkeypatch):
    monkeypatch.setattr(demo, 'session', lambda: pytest.fail('cache required no HTTP'))
    demo.download(data)
    _, archive = demo.cached_source(data, demo.TLC)
    archive.write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='checksum'):
        demo.download(data)


@pytest.mark.parametrize('value', ['', '-666666666', '1.25'])
def test_missing_suppressed_or_fractional_count_is_rejected(tmp_path, value):
    path = tmp_path/'tlc.zip'
    tlc_archive(path, value=value)
    with pytest.raises(ValueError, match='nonnegative'):
        demo.read_tlc(path)


def test_duplicate_source_records_are_rejected(tmp_path):
    path = tmp_path/'source.zip'
    tlc_archive(path, (2020, 2020))
    with pytest.raises(ValueError, match='duplicate TLC'):
        demo.read_tlc(path)
    pl_archive(path, duplicate=True)
    with pytest.raises(ValueError, match='Duplicate Census'):
        demo.read_pl(path)


def test_build_reports_and_preserves_prior_output(data):
    output = data/'reports'
    report = demo.build(data, output)
    assert report['matched_vtds'] == report['zero_population_vtds'] == 2
    assert len(report['label_warnings']) == 2
    assert all(row['difference'] == 0 for row in report['reconciliation'])
    database = data/'processed'/'demographics'/'demographics.duckdb'
    with duckdb.connect(str(database), read_only=True) as db:
        assert db.sql("""SELECT vtd,source_vtd,county_fips,observation_year,geography_vintage,margin_of_error
            FROM demographics.demographics.observations WHERE vtdkey=2020 AND variable='total'""").fetchone() == (
                '03-3', '3-Mar', '48109', 2020, '2024-general', None)
        assert db.sql('SELECT housing_units FROM demographics.demographics.county_population_summary').fetchone() == (2,)
        assert db.sql("SELECT count(*) FROM demographics.demographics.vtd_demographic_coverage "
                      "WHERE coverage_status='zero_population'").fetchone() == (2,)
    assert demo.validate(data, output)['status'] == 'WARN'
    before = database.read_bytes()
    seed_cache(data, demo.TLC, lambda path: tlc_archive(path, (2020,)))
    with pytest.raises(ValueError, match='coverage failed'):
        demo.build(data, output)
    assert database.read_bytes() == before
    audit = json.loads((output/'demographic-data-report.json').read_text())
    assert audit['unmatched_geographies'] == [dict(vtdkey=2021, status='missing_population')]


def test_cli_strict_warn_exit(data, monkeypatch):
    output = data/'reports'
    demo.build(data, output)
    monkeypatch.setattr(sys, 'argv', ['txelections', '--data-dir', str(data), 'demographics',
                                     'validate', '--output', str(output), '--strict'])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 1
