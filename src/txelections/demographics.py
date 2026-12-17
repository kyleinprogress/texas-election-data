"""Acquire and reconcile published TLC and Census population counts."""

import csv
import hashlib
import io
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import duckdb
import requests

from .cli import discover, session, write_json
from .geography import VINTAGE

TLC_DOC = 'https://data.capitol.texas.gov/dataset/vtds'
PL_DOC = 'https://www.census.gov/programs-surveys/decennial-census/about/rdo/summary-files.2020.html'
PL_URL = ('https://www2.census.gov/programs-surveys/decennial/2020/data/'
          '01-Redistricting_File--PL_94-171/Texas/tx2020.pl.zip')
TLC = 'tlc-2020-vtd'
PL = 'census-2020-pl'
IDS = ('CountyFIPS', 'County', 'CNTY', 'VTD', 'CNTYVTD', 'VTDKEY')
LABELS = dict(total='Total population', anglo='Non-Hispanic White alone',
              nanglo='Population other than non-Hispanic White alone', asian='Asian alone or in combination',
              black='Black alone or in combination', hisp='Hispanic or Latino, any race',
              bh='Black or Hispanic, deduplicated', vap='Population age 18 and older')
TLC_LABELS = LABELS | {name+'vap': label+', age 18 and older'
                       for name, label in LABELS.items() if name not in {'total', 'vap'}}
# PL summary file segment and zero-based field position, including its five identifiers.
PL_VARIABLES = {
    'P0010001': (1, 5, 'Total population', 'Population'),
    'P0010003': (1, 7, 'White alone', 'Population'),
    'P0010004': (1, 8, 'Black alone', 'Population'),
    'P0010005': (1, 9, 'American Indian and Alaska Native alone', 'Population'),
    'P0010006': (1, 10, 'Asian alone', 'Population'),
    'P0010007': (1, 11, 'Native Hawaiian and Other Pacific Islander alone', 'Population'),
    'P0010008': (1, 12, 'Some Other Race alone', 'Population'),
    'P0010009': (1, 13, 'Two or more races', 'Population'),
    'P0020002': (1, 77, 'Hispanic or Latino', 'Population'),
    'P0020003': (1, 78, 'Not Hispanic or Latino', 'Population'),
    **{f'P002{i:04d}': (1, 75+i, 'Not Hispanic or Latino: '+label, 'Population')
       for i, label in enumerate(('White alone', 'Black alone', 'American Indian and Alaska Native alone',
                                  'Asian alone', 'Native Hawaiian and Other Pacific Islander alone',
                                  'Some Other Race alone', 'Two or more races'), 5)},
    'P0030001': (2, 5, 'Population age 18 and older', 'Population age 18 and older'),
    'P0040002': (2, 77, 'Hispanic or Latino age 18 and older', 'Population age 18 and older'),
    'P0040005': (2, 80, 'Non-Hispanic White alone age 18 and older', 'Population age 18 and older'),
    'H0010001': (2, 149, 'Housing units', 'Housing units'),
    'H0010002': (2, 150, 'Occupied housing units', 'Housing units'),
    'H0010003': (2, 151, 'Vacant housing units', 'Housing units'),
}
COMPARABLE = dict(total='P0010001', vap='P0030001', anglo='P0020005',
                  anglovap='P0040005', hisp='P0020002', hispvap='P0040002')


CENSUS_SOURCE = dict(publisher='U.S. Census Bureau', url=PL_URL, documentation=PL_DOC,
                     resource_id=None, license='U.S. government public domain',
                     vintage='2020-census', directory='census')


def sources(client):
    metadata = discover(client, 'vtds')
    matches = [r for r in metadata['resources'] if r['name'].casefold() == 'vtds_24pg_pop.zip']
    if len(matches) != 1:
        raise ValueError('Expected one TLC 2024 VTD population archive in CKAN')
    resource = matches[0]
    return {
        TLC: dict(publisher='Texas Legislative Council', url=resource['url'], documentation=TLC_DOC,
                  resource_id=resource['id'], license='CC BY', vintage=VINTAGE, directory='tlc'),
        PL: CENSUS_SOURCE,
    }


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def cache_directory(root):
    return root/'raw'/'demographics'


def manifest_path(root, dataset):
    return cache_directory(root)/f'{dataset}.json'


def cached_source(root, dataset):
    metadata = json.loads(manifest_path(root, dataset).read_text())
    checksum = metadata['sha256']
    if not re.fullmatch('[0-9a-f]{64}', checksum):
        raise ValueError(f'{dataset}: invalid cache checksum')
    metadata['sha256'] = checksum
    path = cache_directory(root)/('tlc' if dataset == TLC else 'census')/f'{checksum}.zip'
    if digest(path) != checksum:
        raise ValueError(f'{dataset}: cache checksum mismatch')
    return metadata, path


def download(root, refresh=False, delay=1.0):
    pending = []
    for dataset in (TLC, PL):
        if not refresh and manifest_path(root, dataset).exists():
            cached_source(root, dataset)
            print(f'Cached: {dataset}')
        else:
            pending.append(dataset)
    if not pending:
        return
    cache = cache_directory(root)
    cache.mkdir(parents=True, exist_ok=True)
    failures = []
    with session() as client, TemporaryDirectory(dir=cache) as temp:
        inventory = {PL: CENSUS_SOURCE}
        if TLC in pending:
            try:
                inventory.update(sources(client))
            except (requests.RequestException, ValueError, KeyError) as exc:
                failures.append(f'{TLC}: {exc}')
                pending.remove(TLC)
        for dataset in pending:
            metadata = inventory[dataset]
            staging = Path(temp)/f'{dataset}.zip'
            try:
                if delay:
                    time.sleep(delay)
                with client.get(metadata['url'], timeout=(15, 120), stream=True) as response:
                    response.raise_for_status()
                    with staging.open('wb') as stream:
                        for chunk in response.iter_content(1024*1024):
                            stream.write(chunk)
                checksum = digest(staging)
                with ZipFile(staging) as archive:
                    if not archive.namelist():
                        raise ValueError('Empty archive')
                directory = cache/metadata['directory']
                directory.mkdir(exist_ok=True)
                path = directory/f'{checksum}.zip'
                try:
                    os.link(staging, path)
                except FileExistsError:
                    if digest(path) != checksum:
                        raise ValueError('Existing immutable payload has wrong checksum')
                write_json(manifest_path(root, dataset), dict(
                    **metadata, dataset=dataset, observation_year=2020, observed_on='2020-04-01',
                    sha256=checksum, fetched_at=datetime.now(timezone.utc).isoformat()))
                print(f'Downloaded: {dataset} ({checksum})')
            except (OSError, ValueError, RuntimeError, requests.RequestException) as exc:
                failures.append(f'{dataset}: {exc}')
    if failures:
        raise ValueError('Incomplete demographic acquisition: '+'; '.join(failures))


def count(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9]+', value):
        raise ValueError(f'Expected a nonnegative enumerated count, got {value!r}')
    return int(value)


def read_tlc(path):
    rows = {}
    with ZipFile(path) as archive:
        expected = 'VTDs_24PG_Pop.txt'
        if archive.namelist().count(expected) != 1:
            raise ValueError('Expected one TLC population text member')
        with archive.open(expected) as member:
            reader = csv.DictReader(io.TextIOWrapper(member, encoding='utf-8-sig'))
            expected_fields = {*IDS, *TLC_LABELS}
            fields = reader.fieldnames or []
            if set(fields) != expected_fields or len(fields) != len(expected_fields):
                raise ValueError('Unexpected TLC population columns')
            for row in reader:
                key = count(row['VTDKEY'])
                if key <= 0 or key in rows or None in row:
                    raise ValueError(f'Invalid or duplicate TLC VTDKEY: {key}')
                county = row['CountyFIPS']
                if not re.fullmatch('[0-9]{3}', county) or int(county) != count(row['CNTY']) or not row['VTD']:
                    raise ValueError(f'Invalid TLC county or VTD identifier: {key}')
                values = {name: count(row[name]) for name in TLC_LABELS}
                if (values['vap'] > values['total'] or values['anglo']+values['nanglo'] != values['total']
                        or values['anglovap']+values['nanglovap'] != values['vap']):
                    raise ValueError(f'Population universes disagree for VTDKEY {key}')
                for name in ('anglo','nanglo','asian','black','hisp','bh'):
                    if name in values and values[name+'vap'] > values[name]:
                        raise ValueError(f'Age subset exceeds total for VTDKEY {key}: {name}')
                rows[key] = (f'48{county}', row['VTD'], row['CNTYVTD'], row['County'], values)
    return rows


def read_pl(path):
    geographies = {}
    with ZipFile(path) as archive:
        with archive.open('txgeo2020.pl') as stream:
            for record in stream:
                if record.split(b'|', 3)[2] not in {b'040', b'050'}:
                    continue
                fields = record.split(b'|', 10)
                logrecno = fields[7]
                geoid = fields[9].decode('ascii')
                pattern = r'48' if fields[2] == b'040' else r'48[0-9]{3}'
                if not re.fullmatch(pattern, geoid) or logrecno in geographies or geoid in geographies.values():
                    raise ValueError(f'Invalid or duplicate Census geography: {geoid}')
                geographies[logrecno] = geoid
        rows = {geoid: {} for geoid in geographies.values()}
        for segment in (1, 2):
            fields = {name: col for name, (seg, col, *_) in PL_VARIABLES.items() if seg == segment}
            seen = set()
            with archive.open(f'tx0000{segment}2020.pl') as stream:
                for record in stream:
                    header = record.split(b'|', 5)
                    logrecno = header[4]
                    if logrecno not in geographies:
                        continue
                    if logrecno in seen:
                        raise ValueError(f'Duplicate Census segment record: {logrecno!r}')
                    seen.add(logrecno)
                    raw = record.rstrip(b'\r\n').split(b'|')
                    if len(raw) != {1:149, 2:152}[segment] or raw[3] != f'{segment:02d}'.encode():
                        raise ValueError('Unexpected Census PL segment layout')
                    rows[geographies[logrecno]].update({name: count(raw[col].decode()) for name, col in fields.items()})
            if seen != geographies.keys():
                raise ValueError(f'Missing Census segment {segment} records')
    for geoid, values in rows.items():
        if (values['P0030001'] > values['P0010001']
                or values['H0010002'] + values['H0010003'] != values['H0010001']
                or values['P0020002'] + values['P0020003'] != values['P0010001']
                or sum(values[f'P001{i:04d}'] for i in range(3, 10)) != values['P0010001']
                or sum(values[f'P002{i:04d}'] for i in range(5, 12)) != values['P0020003']):
            raise ValueError(f'Census population or housing universes disagree: {geoid}')
    return rows


def inspect_population(root, tlc, pl):
    from .spatial import spatial_connection

    spatial = root/'processed'/'geography'/'spatial.duckdb'
    with spatial_connection(spatial, read_only=True) as db:
        boundary = dict((key, (county, vtd, code)) for key, county, vtd, code in db.execute(
            'SELECT vtdkey,county_fips,vtd,source_cntyvtd FROM geography.vtd WHERE geography_vintage=?', [VINTAGE]
        ).fetchall())
        counties = {row[0] for row in db.execute(
            'SELECT county_fips FROM geography.county WHERE geography_vintage=?', [VINTAGE]).fetchall()}
    if not boundary or not counties:
        raise ValueError('No verified 2024 spatial layer found')
    def matches(key):
        county, _, code, *_ = tlc[key]
        return key in boundary and (county, code) == (boundary[key][0], boundary[key][2])

    label_warnings = [
        dict(vtdkey=key, status='WARN', description='Source VTD label differs; VTDKEY, county and TLC CNTYVTD agree',
             source_label=tlc[key][1], boundary_label=boundary[key][1],
             source_cntyvtd=tlc[key][2], county_fips=tlc[key][0])
        for key in sorted(tlc.keys() & boundary.keys()) if matches(key) and tlc[key][1] != boundary[key][1]
    ]
    unmatched = [
        dict(vtdkey=key, status='missing_population') for key in sorted(boundary.keys()-tlc.keys())
    ] + [
        dict(vtdkey=key, status='missing_boundary') for key in sorted(tlc.keys()-boundary.keys())
    ] + [
        dict(vtdkey=key, status='conflicting_identifier', expected=boundary[key], observed=tlc[key][:3])
        for key in sorted(tlc.keys() & boundary.keys()) if not matches(key)
    ]
    county_unmatched = sorted(set(pl) ^ (counties | {'48'}))
    if not county_unmatched:
        for variable in PL_VARIABLES:
            county_sum = sum(pl[geoid][variable] for geoid in counties)
            if pl['48'][variable] != county_sum:
                raise ValueError(f'Official state and county totals disagree for {variable}')
    sums = {geoid: dict.fromkeys(COMPARABLE, 0) for geoid in counties | {'48'}}
    coverage = {geoid: dict(county_fips=geoid, expected=0, matched=0, zero_population=0)
                for geoid in sorted(counties)}
    for county, _, _ in boundary.values():
        coverage[county]['expected'] += 1
    for key, (county, vtd, _, _, values) in tlc.items():
        if not matches(key):
            continue
        coverage[county]['matched'] += 1
        coverage[county]['zero_population'] += values['total'] == 0
        for variable in COMPARABLE:
            sums[county][variable] += values[variable]
            sums['48'][variable] += values[variable]
    reconciliations = []
    for geoid in sorted(sums.keys() & pl.keys()):
        for tlc_id, census_id in COMPARABLE.items():
            expected, actual = pl[geoid][census_id], sums[geoid][tlc_id]
            difference = actual-expected
            reconciliations.append(dict(
                geoid=geoid, tlc_variable=tlc_id, census_variable=census_id, official=expected,
                imported=actual, allocated=None, difference=difference, absolute_difference=abs(difference),
                percent_difference=100*difference/expected if expected else None,
                observation_year=2020, reference_vintage='2020-census', target_vintage=VINTAGE,
                source_url=PL_URL, status='WARN' if difference else 'PASS',
                explanation='Published TLC counts may reflect geographic adjustments; no custom allocation performed.'
                if difference else None))
    for geoid, official in sorted(pl.items()):
        for variable in ('H0010001', 'H0010002', 'H0010003'):
            reconciliations.append(dict(
                geoid=geoid, tlc_variable=None, census_variable=variable, official=official[variable],
                imported=official[variable], allocated=None, difference=0, absolute_difference=0,
                percent_difference=0 if official[variable] else None, observation_year=2020,
                reference_vintage='2020-census', target_vintage=None, source_url=PL_URL,
                status='PASS', explanation='Original Census geography and counts; no VTD housing allocation.'))
    return dict(schema_version=1, geography_vintage=VINTAGE, observation_year=2020,
                expected_vtds=len(boundary), matched_vtds=sum(row['matched'] for row in coverage.values()),
                zero_population_vtds=sum(row['zero_population'] for row in coverage.values()),
                geographic_coverage=list(coverage.values()), unmatched_geographies=unmatched,
                unmatched_county_geoids=county_unmatched, reconciliation=reconciliations, label_warnings=label_warnings,
                allocation_summary=[dict(method='published TLC VTD counts', status='NOT_APPLICABLE',
                                         custom_allocation=False, population_published=sums['48']['total'],
                                         block_lineage_status='NOT_VERIFIED')],
                status=('FAIL' if unmatched or county_unmatched else
                        'WARN' if label_warnings or any(row['status']=='WARN' for row in reconciliations) else 'PASS'))


def report_files(output, report):
    output.mkdir(parents=True, exist_ok=True)
    write_json(output/'demographic-data-report.json', report)
    exports = {
        'source-inventory': ('sources', ['dataset']),
        'population-reconciliation': ('reconciliation', ['geoid', 'census_variable', 'status']),
        'geographic-coverage': ('geographic_coverage', ['county_fips', 'expected', 'matched', 'zero_population']),
        'unmatched-geographies': ('unmatched_geographies', ['vtdkey', 'status']),
        'allocation-summary': ('allocation_summary', ['method', 'status']),
        'data-quality-flags': ('flags', ['status', 'description']),
    }
    for name, (key, fields) in exports.items():
        rows = report[key]
        fields = list(dict.fromkeys(fields+[field for row in rows for field in row]))
        with (output/f'{name}.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fields, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    statewide = {row['tlc_variable']: row['imported'] for row in report['reconciliation']
                 if row['geoid']=='48' and row['tlc_variable']}
    mismatches = sum(row['status']=='WARN' for row in report['reconciliation'])
    (output/'demographic-data-report.md').write_text(f"""# Texas demographic baseline

**{report['status']}**. Published 2020 Census population on TLC 2024 VTDs.

- VTD coverage: {report['matched_vtds']:,} / {report['expected_vtds']:,}.
- VTDs with explicitly reported zero population: {report['zero_population_vtds']:,}.
- Comparable statewide population: {statewide.get('total', 'unavailable')}.
- Comparable statewide voting-age population: {statewide.get('vap', 'unavailable')}.
- Nonmatching reconciliation rows: {mismatches:,}.

The VTD source supplies total population, age 18 and older, and TLC race
and ethnicity categories for both universes. Under-18 counts are derived by
subtraction. The 2020 Census Texas PL summary provides state and county
race, ethnicity and housing occupancy counts. These are enumerated counts
with Census disclosure avoidance, not ACS estimates. Categories can
overlap. VAP does not imply citizenship, registration or voting.

The alignment uses published VTD counts and checks VTDKEY, county FIPS and
VTD identifier against the verified spatial layer. No custom weights or
crosswalk were used. Block-level lineage is unverified. ACS, CVAP and VTD
housing are outside this build and require separately reviewed sources or
alignment methodology.

Sources: [Texas Legislative Council]({TLC_DOC}) and [U.S. Census Bureau]({PL_DOC}).
The JSON and CSVs carry checksums, geographic coverage, and reference differences.
""", encoding='utf-8')


def publish_database(path, tlc, pl, metadata, report):
    import pyarrow as pa

    variables = []
    for dataset, labels in [(TLC, TLC_LABELS), (PL, PL_VARIABLES)]:
        for variable, definition in labels.items():
            if dataset == TLC:
                label = definition
                universe = 'Population age 18 and older' if variable.endswith('vap') else 'Population'
            else:
                _, _, label, universe = definition
            variables.append(dict(dataset=dataset, variable=variable, label=label, universe=universe,
                                  unit='housing units' if universe == 'Housing units' else 'people'))

    canonical_labels = {row['vtdkey']: row['boundary_label'] for row in report['label_warnings']}

    def observations():
        for key, (county, vtd, source_code, name, values) in tlc.items():
            for variable, value in values.items():
                yield dict(dataset=TLC, geographic_id=str(key), geographic_type='vtd',
                           geography_vintage=VINTAGE, county_fips=county, vtdkey=key, vtd=canonical_labels.get(key, vtd), source_vtd=vtd,
                           source_cntyvtd=source_code, geography_name=name,
                           measurement_type='geographically allocated count', variable=variable, value=value)
        for geoid, values in pl.items():
            for variable, value in values.items():
                yield dict(dataset=PL, geographic_id=geoid,
                           geographic_type='state' if geoid=='48' else 'county',
                           geography_vintage='2020-census', county_fips=None if geoid=='48' else geoid,
                           vtdkey=None, vtd=None, source_vtd=None, source_cntyvtd=None, geography_name=None,
                           measurement_type='enumerated count', variable=variable, value=value)

    with duckdb.connect(str(path/'demographics.duckdb')) as db:
        db.execute('CREATE SCHEMA demographics')
        for table, records in [('datasets', metadata), ('variables', variables), ('source_counts', list(observations()))]:
            db.register('incoming', pa.Table.from_pylist(records))
            db.execute(f'CREATE TABLE demographics.demographics.{table} AS SELECT * FROM incoming')
            db.unregister('incoming')
        db.execute('''CREATE VIEW demographics.demographics.observations AS
            SELECT s.*,d.publisher,d.observation_year,d.observed_on,d.url AS source_url,d.sha256,
                   v.label,v.unit,v.universe,NULL::DOUBLE AS margin_of_error,
                   CASE WHEN s.geographic_type='vtd' THEN 'TLC published VTD aggregation' END AS allocation_method
            FROM demographics.demographics.source_counts s
            JOIN demographics.demographics.datasets d USING (dataset)
            JOIN demographics.demographics.variables v USING (dataset,variable)''')
        db.execute('''CREATE VIEW demographics.demographics.vtd_population_summary AS
            SELECT geography_vintage,vtdkey,county_fips,observation_year,measurement_type,
                   max(value) FILTER (WHERE variable='total') AS population,
                   max(value) FILTER (WHERE variable='vap') AS voting_age_population,
                   population-voting_age_population AS under_18_derived
            FROM demographics.demographics.observations WHERE geographic_type='vtd' GROUP BY ALL''')
        db.execute('''CREATE VIEW demographics.demographics.county_population_summary AS
            SELECT geographic_id AS county_fips,geography_vintage,observation_year,measurement_type,
                   max(value) FILTER (WHERE variable='P0010001') AS population,
                   max(value) FILTER (WHERE variable='P0030001') AS voting_age_population,
                   population-voting_age_population AS under_18_derived,
                   max(value) FILTER (WHERE variable='H0010001') AS housing_units,
                   max(value) FILTER (WHERE variable='H0010002') AS occupied_units,
                   max(value) FILTER (WHERE variable='H0010003') AS vacant_units
            FROM demographics.demographics.observations WHERE geographic_type='county' GROUP BY ALL''')
        db.execute('''CREATE VIEW demographics.demographics.vtd_demographic_coverage AS
            SELECT geography_vintage,vtdkey,county_fips,observation_year,measurement_type,
                   CASE WHEN population IS NULL THEN 'missing'
                        WHEN population=0 THEN 'zero_population' ELSE 'covered' END AS coverage_status
            FROM demographics.demographics.vtd_population_summary''')
        db.register('incoming', pa.Table.from_pylist(report['flags'], schema=pa.schema([
            ('status', pa.string()), ('description', pa.string()), ('vtdkey', pa.int64()),
            ('source_label', pa.string()), ('boundary_label', pa.string()),
            ('source_cntyvtd', pa.string()), ('county_fips', pa.string()),
        ])))
        db.execute('CREATE TABLE demographics.demographics.data_quality_flags AS SELECT * FROM incoming')
        db.unregister('incoming')
        for file, sql in {
            'vtd-population': 'SELECT * FROM demographics.demographics.vtd_population_summary ORDER BY vtdkey',
            'vtd-demographics': "SELECT * FROM demographics.demographics.observations WHERE geographic_type='vtd' ORDER BY vtdkey,variable",
            'county-demographics': "SELECT * FROM demographics.demographics.observations WHERE geographic_type='county' ORDER BY geographic_id,variable",
        }.items():
            db.execute(f'COPY ({sql}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)', [str(path/f'{file}.parquet')])


def build(root, output):
    tlc_metadata, tlc_path = cached_source(root, TLC)
    pl_metadata, pl_path = cached_source(root, PL)
    metadata = [tlc_metadata, pl_metadata]
    tlc, pl = read_tlc(tlc_path), read_pl(pl_path)
    report = inspect_population(root, tlc, pl)
    report['sources'] = metadata
    report['flags'] = [
        *report['label_warnings'],
        dict(status='NOT_VERIFIED', description='Block-level source assignment not present in the selected inputs', vtdkey=None,
             source_label=None, boundary_label=None, source_cntyvtd=None, county_fips=None),
        dict(status='NOT_APPLICABLE', description='No ACS estimates or margins of error in the decennial build'),
        *[dict(status='FAIL', description=str(row)) for row in report['unmatched_geographies']],
        *[dict(status='FAIL', description=f'County or state GEOID missing or unexpected: {geoid}')
          for geoid in report['unmatched_county_geoids']],
    ]
    if report['status'] == 'FAIL':
        report_files(output, report)
        raise ValueError('Demographic geographic coverage failed; published data preserved')
    out = root/'processed'/'demographics'
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as directory:
        staging = Path(directory)
        publish_database(staging, tlc, pl, metadata, report)
        write_json(staging/'provenance.json', metadata)
        write_json(staging/'validation.json', report)
        report_files(output, report)
        for file in sorted(staging.iterdir()):
            file.replace(out/file.name)
    return report


def validate(root, output):
    out = root/'processed'/'demographics'
    report = json.loads((out/'validation.json').read_text())
    checks = []
    for source in report['sources']:
        try:
            current, _ = cached_source(root, source['dataset'])
            if current['sha256'] != source['sha256']:
                raise ValueError('Cache does not match published source')
        except (OSError, ValueError, KeyError) as exc:
            checks.append(dict(status='FAIL', description=f"{source['dataset']}: {exc}"))
    with duckdb.connect(str(out/'demographics.duckdb'), read_only=True) as db:
        actual = db.execute('''SELECT count(*),count(DISTINCT vtdkey),sum(population),sum(voting_age_population)
            FROM demographics.demographics.vtd_population_summary''').fetchone()
        totals = {row['tlc_variable']: row['imported'] for row in report['reconciliation'] if row['geoid']=='48'}
        expected = report['matched_vtds']
        if actual != (expected, expected, totals.get('total'), totals.get('vap')):
            checks.append(dict(status='FAIL', description='Published VTD counts or totals differ from build validation'))
        for table, filename, predicate in [
            ('vtd_population_summary','vtd-population','true'),
            ('observations','vtd-demographics',"geographic_type='vtd'"),
            ('observations','county-demographics',"geographic_type='county'"),
        ]:
            path = out/f'{filename}.parquet'
            if not path.exists():
                checks.append(dict(status='FAIL', description=f'Missing export: {path.name}'))
                continue
            difference = db.execute(f'''WITH a AS (SELECT * FROM demographics.demographics.{table} WHERE {predicate}),
                b AS (SELECT * FROM read_parquet(?))
                SELECT (SELECT count(*) FROM (SELECT * FROM a EXCEPT ALL SELECT * FROM b)) +
                       (SELECT count(*) FROM (SELECT * FROM b EXCEPT ALL SELECT * FROM a))''', [str(path)]).fetchone()[0]
            if difference:
                checks.append(dict(status='FAIL', description=f'Database and {path.name} differ'))
    report['flags'].extend(checks)
    if checks:
        report['status'] = 'FAIL'
    report_files(output, report)
    return report


def run(root, action, output, refresh, delay, strict):
    if action == 'discover':
        with session() as client:
            print(json.dumps(sources(client), indent=2))
        return 0
    if action == 'status':
        for dataset in (TLC, PL):
            try:
                metadata, _ = cached_source(root, dataset)
                print(f"{dataset}: cached ({metadata['sha256']})")
            except (OSError, ValueError, KeyError) as exc:
                print(f'{dataset}: unavailable ({exc})')
        published = root/'processed'/'demographics'/'validation.json'
        print(f"Published: {json.loads(published.read_text())['status'] if published.exists() else 'absent'}")
        return 0
    if action in {'download', 'sync'}:
        download(root, refresh, delay)
    if action == 'download':
        return 0
    if action in {'build', 'sync'}:
        report = build(root, output)
    if action in {'validate', 'sync'}:
        report = validate(root, output)
    print(f"{report['status']}: {report['matched_vtds']:,}/{report['expected_vtds']:,} VTDs. Reports: {output}")
    return int(report['status'] == 'FAIL' or (strict and report['status'] == 'WARN'))
