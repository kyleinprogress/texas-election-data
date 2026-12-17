"""Verify published VTD identifiers against the official TLC boundary archive."""

import hashlib
import json
from collections import Counter
from zipfile import ZipFile

import duckdb
import shapefile

RESOURCE = 'https://data.capitol.texas.gov/dataset/vtds/resource/906f47e4-4e39-4156-b1bd-4969be0b2780'
ARCHIVE_URL = ('https://data.capitol.texas.gov/dataset/4d8298d0-d176-4c19-b174-42837027b73e'
               '/resource/906f47e4-4e39-4156-b1bd-4969be0b2780/download/vtds_24pg.zip')
VINTAGE = '2024-general'


def boundary_pairs(path):
    with ZipFile(path) as archive:
        shapes = [name for name in archive.namelist() if name.lower().endswith('.shp')]
        if len(shapes) != 1:
            raise ValueError('Expected exactly one shapefile in the TLC archive')
        members = {name.lower(): name for name in archive.namelist()}
        stem = shapes[0][:-4].lower()
        with archive.open(members[stem+'.dbf']) as dbf, shapefile.Reader(dbf=dbf) as reader:
            pairs = []
            for row in reader.iterRecords(fields=['VTDKEY', 'CNTYVTD', 'CNTY', 'CNTYKEY', 'VTD']):
                county, county_key, vtd = row['CNTY'], row['CNTYKEY'], row['VTD']
                if not isinstance(county, int) or county not in range(1, 508, 2) or not vtd:
                    raise ValueError(f"Invalid county or VTD for boundary key {row['VTDKEY']}")
                if row['CNTYVTD'] != f'{county_key}{vtd}':
                    raise ValueError(f"Unexpected boundary CNTYVTD for key {row['VTDKEY']}")
                # TLC shapefile CNTYVTD uses CNTYKEY, while election files use county FIPS.
                pairs.append((row['VTDKEY'], f'{county:03d}{vtd}'))
            if len(pairs) != reader.numRecords:
                raise ValueError('Boundary DBF contains deleted or unreadable records')
        with archive.open(shapes[0]) as shp, shapefile.Reader(shp=shp) as reader:
            if sum(1 for _ in reader.iterShapes()) != len(pairs):
                raise ValueError('Boundary geometry and attribute record counts differ')
    return pairs


def duplicates(values):
    return sorted(value for value, n in Counter(values).items() if n > 1)


def verify_boundaries(database, archive, output):
    with archive.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    rows = boundary_pairs(archive)
    if not rows or any(not isinstance(key, (int, float)) or key <= 0 or key % 1 != 0 or not isinstance(code, str) or not code
                       for key, code in rows):
        raise ValueError('Missing or invalid boundary identifiers')
    rows = [(int(key), code) for key, code in rows]
    boundary = set(rows)
    boundary_by_key = dict(sorted(boundary))
    keys = boundary_by_key.keys()
    report = dict(vintage=VINTAGE, source=RESOURCE, archive_url=ARCHIVE_URL,
                  sha256=checksum, comparison_code='three-digit CNTY FIPS + VTD', boundary_features=len(rows),
                  duplicate_boundary_keys=duplicates(key for key, _ in rows),
                  duplicate_boundary_codes=duplicates(code for _, code in rows), datasets=[])
    with duckdb.connect(str(database), read_only=True) as db:
        for table in ('turnout', 'results'):
            records = db.execute(f'SELECT DISTINCT package,vintage,vtdkey,cntyvtd FROM {table} '
                                 'ORDER BY ALL').fetchall()
            groups = {}
            for election, vintage, key, code in records:
                groups.setdefault((election, vintage), set()).add((key, code))
            for (election, vintage), pairs in groups.items():
                item = dict(table=table, election=election, vintage=vintage, identifiers=len(pairs))
                report['datasets'].append(item)
                if vintage != VINTAGE:
                    item.update(status='NOT_VERIFIED')
                    continue
                order = lambda pair: (str(pair[0]), str(pair[1]))
                conflicts = {pair for pair in pairs-boundary if pair[0] in keys}
                missing = pairs-boundary-conflicts
                boundary_only = boundary-pairs
                item.update(matched=len(pairs & boundary), missing_keys=sorted(missing, key=order),
                            conflicting_codes=[dict(vtdkey=key, election_code=code,
                                                    boundary_code=boundary_by_key[key])
                                               for key, code in sorted(conflicts, key=order)],
                            boundary_only_count=len(boundary_only),
                            boundary_only=sorted(boundary_only, key=order) if table == 'turnout' else [],
                            status='FAIL' if missing or conflicts or (table == 'turnout' and boundary_only) else 'PASS')
    turnout_elections = {row['election'] for row in report['datasets']
                         if row['table'] == 'turnout' and row['vintage'] == VINTAGE}
    verified_elections = {row['election'] for row in report['datasets'] if row['vintage'] == VINTAGE}
    report['missing_turnout_elections'] = sorted(verified_elections-turnout_elections)
    failed = (not turnout_elections or report['missing_turnout_elections'] or report['duplicate_boundary_keys']
              or report['duplicate_boundary_codes'] or any(row['status'] == 'FAIL' for row in report['datasets']))
    report['status'] = 'FAIL' if failed else 'PASS'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2)+'\n')
    print(f"{report['status']}: {len(rows):,} boundary features. Report: {output}")
    return int(bool(failed))
