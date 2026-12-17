"""Build and audit the standalone Texas geography layer."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import duckdb
import geopandas as gpd
import numpy as np
import shapely
from pyproj import CRS

from .cli import session, write_json
from .geography import ARCHIVE_URL, RESOURCE, VINTAGE, verify_boundaries

COUNTY_URL = 'https://www2.census.gov/geo/tiger/TIGER2024/COUNTY/tl_2024_us_county.zip'
SOURCES = {
    'vtd': ('vtds_24pg.zip', ARCHIVE_URL, RESOURCE),
    'county': ('tl_2024_us_county.zip', COUNTY_URL,
               'https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.2024.html'),
}
ANALYTICAL_CRS = 'EPSG:5070'
WEB_CRS = 'EPSG:4326'
AREA_TOLERANCE = 1.0
SIMPLIFY_METERS = 25
COUNTIES = {f'48{code:03}' for code in range(1, 508, 2)}


def download(cache):
    cache.mkdir(parents=True, exist_ok=True)
    with session() as client, TemporaryDirectory(dir=cache) as temp:
        for filename, url, _ in SOURCES.values():
            target = cache/filename
            if not target.exists():
                staging = Path(temp)/filename
                with client.get(url, timeout=(15, 120), stream=True) as response:
                    response.raise_for_status()
                    with staging.open('wb') as stream:
                        for chunk in response.iter_content(1024*1024):
                            stream.write(chunk)
                with ZipFile(staging) as archive:
                    if not any(name.lower().endswith('.shp') for name in archive.namelist()):
                        raise ValueError(f'No shapefile in {filename}')
                # A concurrent run may already have cached the same archive.
                try:
                    os.link(staging, target)
                except FileExistsError:
                    pass
            print(f'{filename}: {url}')


def load_source(cache, layer):
    filename, url, documentation = SOURCES[layer]
    path = cache/filename
    with path.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    frame = gpd.read_file(f'zip://{path.resolve()}', engine='pyogrio',
                          **({'where': "STATEFP = '48'"} if layer == 'county' else {}))
    if frame.crs is None or not (frame.crs.is_projected or frame.crs.is_geographic):
        raise ValueError(f'{layer}: missing or unsupported horizontal source CRS')
    fields = frame.columns
    frame = frame.rename(columns={col: col.lower() for col in fields})
    frame['geography_vintage'] = VINTAGE
    if layer == 'vtd':
        # The identifier verifier checks integral VTDKEY and county FIPS upstream.
        frame['vtdkey'] = frame.vtdkey.astype('int64')
        frame['county_fips'] = frame.cnty.map(lambda code: f'48{code:03d}')
        frame['source_cntyvtd'] = frame.cntyvtd
        frame['cntyvtd'] = frame.county_fips.str[2:] + frame.vtd
        frame = frame.sort_values('vtdkey', ignore_index=True)
    else:
        frame['county_fips'] = frame.geoid
        frame = frame.sort_values('county_fips', ignore_index=True)
    provenance = dict(layer=layer, vintage=VINTAGE, archive=filename, source_url=url,
                      documentation=documentation, sha256=checksum,
                      source_crs=frame.crs.to_wkt(), source_crs_name=frame.crs.name,
                      analytical_crs=ANALYTICAL_CRS, visualization_crs=WEB_CRS)
    return frame, provenance


def geometry_issues(frame, key):
    issues = []
    for identifier, geom in zip(frame[key], frame.geometry):
        if geom is None:
            reason = 'missing geometry'
        elif geom.is_empty:
            reason = 'empty geometry'
        elif geom.geom_type not in {'Polygon', 'MultiPolygon'}:
            reason = f'unexpected {geom.geom_type}'
        elif not np.isfinite(shapely.get_coordinates(geom)).all():
            reason = 'nonfinite coordinates'
        elif not geom.is_valid:
            reason = shapely.is_valid_reason(geom)
        else:
            continue
        issues.append(dict(identifier=str(identifier), reason=reason))
    return issues


def repair_invalid_polygons(frame, key):
    """Preserve the source frame and log polygon repairs used in derivatives."""
    repaired = frame.copy()
    changes = []
    for index, geom in frame.geometry.items():
        if (geom is None or geom.is_empty or geom.geom_type not in {'Polygon', 'MultiPolygon'}
                or not np.isfinite(shapely.get_coordinates(geom)).all() or geom.is_valid):
            continue
        valid = shapely.make_valid(geom)
        parts = [part for part in shapely.get_parts(valid) if part.geom_type in {'Polygon', 'MultiPolygon'}]
        if not parts:
            continue
        replacement = shapely.union_all(parts)
        repaired.at[index, frame.geometry.name] = replacement
        changes.append(dict(identifier=str(frame.at[index, key]), reason=shapely.is_valid_reason(geom),
                            method='make_valid polygonal components',
                            discarded_nonpolygonal_components=len(shapely.get_parts(valid))-len(parts)))
    return repaired, changes


def overlaps(frame, key):
    shapes = frame.geometry.to_numpy()
    left, right = shapely.STRtree(shapes).query(shapes, predicate='intersects')
    unique = left < right
    left, right = left[unique], right[unique]
    area = shapely.area(shapely.intersection(shapes[left], shapes[right]))
    keys = frame[key].to_numpy()
    return [dict(first=str(keys[a]), second=str(keys[b]), square_meters=round(float(size), 3))
            for a, b, size in zip(left, right, area) if size > AREA_TOLERANCE]


def topology(vtd, county):
    vtd_overlaps = overlaps(vtd, 'vtdkey')
    county_overlaps = overlaps(county, 'county_fips')
    containment = []
    coverage = []
    county_shapes = county.set_index('county_fips').geometry
    for fips, group in vtd.groupby('county_fips', sort=True):
        boundary = county_shapes[fips]
        geoms = group.geometry.to_numpy()
        outside = shapely.area(shapely.difference(geoms, boundary))
        for key, size in zip(group.vtdkey, outside):
            if size > AREA_TOLERANCE:
                containment.append(dict(vtdkey=int(key), county_fips=fips,
                                        outside_square_meters=round(float(size), 3)))
        union = shapely.union_all(geoms)
        uncovered = boundary.difference(union)
        # Components wholly inside a county are candidate internal gaps.
        internal = [part for part in shapely.get_parts(uncovered)
                    if part.area > AREA_TOLERANCE and not part.intersects(boundary.boundary)]
        coverage.append(dict(county_fips=fips, uncovered_square_meters=round(uncovered.area, 3),
                             outside_square_meters=round(union.difference(boundary).area, 3),
                             internal_gap_count=len(internal),
                             internal_gap_square_meters=round(sum(part.area for part in internal), 3)))
    return dict(vtd_overlaps=vtd_overlaps, county_overlaps=county_overlaps,
                vtd_outside_county=containment, county_coverage=coverage)


def quality_status(report):
    if any(report['geometry_issues'][key] for key in report['geometry_issues']
           if not key.endswith('_source')):
        return 'FAIL'
    if (any(report['geometry_repairs'].values()) or report['vtd_overlaps']
            or report['county_overlaps'] or report['vtd_outside_county']
            or any(row['uncovered_square_meters'] > AREA_TOLERANCE for row in report['county_coverage'])):
        return 'WARN'
    return 'PASS'


def spatial_connection(path, *, read_only=False):
    db = duckdb.connect(str(path), read_only=read_only)
    try:
        db.execute('LOAD spatial')
    except duckdb.Error:
        try:
            db.execute('INSTALL spatial')
            db.execute('LOAD spatial')
        except duckdb.Error:
            db.close()
            raise
    return db


def build(root):
    cache = root/'geography'/VINTAGE
    out = root/'processed'/'geography'
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as directory:
        temp = Path(directory)
        if verify_boundaries(root/'processed'/'elections.duckdb', cache/SOURCES['vtd'][0],
                             temp/'identifiers.json'):
            write_json(out/'identifiers.json', json.loads((temp/'identifiers.json').read_text()))
            raise ValueError('Election and boundary identifiers failed verification')

        frames = {}
        provenance = []
        geometry = {}
        repairs = {}
        cleaned = {}
        for layer, key in [('vtd', 'vtdkey'), ('county', 'county_fips')]:
            frame, source = load_source(cache, layer)
            frames[layer] = frame
            provenance.append(source)
            geometry[layer+'_source'] = geometry_issues(frame, key)
            cleaned[layer], repairs[layer] = repair_invalid_polygons(frame, key)
            geometry[layer+'_repaired'] = geometry_issues(cleaned[layer], key)
        report = dict(vintage=VINTAGE, status='FAIL', geometry_issues=geometry,
                      geometry_repairs=repairs, feature_counts={layer: len(frame) for layer, frame in frames.items()},
                      area_tolerance_square_meters=AREA_TOLERANCE, sources=provenance)
        county_ids = frames['county'].county_fips
        report['missing_counties'] = sorted(COUNTIES-set(county_ids))
        report['unexpected_counties'] = sorted(set(county_ids)-COUNTIES)
        report['duplicate_counties'] = sorted(set(county_ids[county_ids.duplicated()]))
        report['uncovered_county_keys'] = sorted(COUNTIES-set(frames['vtd'].county_fips))
        report['unknown_vtd_counties'] = sorted(set(frames['vtd'].county_fips)-COUNTIES)
        if any(issues for key, issues in geometry.items() if not key.endswith('_source')) or any(report[key] for key in (
            'missing_counties', 'unexpected_counties', 'duplicate_counties',
            'uncovered_county_keys', 'unknown_vtd_counties',
        )):
            write_json(out/'spatial-audit.json', report)
            raise ValueError('Geometry or county identifier checks failed; see spatial-audit.json')

        projected = {layer: frame.to_crs(ANALYTICAL_CRS) for layer, frame in cleaned.items()}
        for layer, key in [('vtd', 'vtdkey'), ('county', 'county_fips')]:
            geometry[layer+'_5070'] = geometry_issues(projected[layer], key)
        if any(issues for key, issues in geometry.items() if not key.endswith('_source')):
            write_json(out/'spatial-audit.json', report)
            raise ValueError('Reprojected geometry failed validation; see spatial-audit.json')
        report.update(topology(projected['vtd'], projected['county']))
        report['status'] = quality_status(report)
        report['simplification_tolerance_meters'] = SIMPLIFY_METERS
        report['simplification'] = {}
        for layer, frame in frames.items():
            metric = projected[layer]
            shapes = metric.geometry.to_numpy()
            if shapely.coverage_is_valid(shapes):
                simplified = shapely.coverage_simplify(shapes, SIMPLIFY_METERS)
                method = 'coverage'
            else:
                simplified = shapely.simplify(shapes, SIMPLIFY_METERS, preserve_topology=True)
                method = 'per_feature'
            report['simplification'][layer] = method
            web = metric.to_crs(WEB_CRS)
            simplified_web = metric.set_geometry(gpd.GeoSeries(simplified, index=metric.index,
                                                                crs=metric.crs)).to_crs(WEB_CRS)
            key = 'vtdkey' if layer == 'vtd' else 'county_fips'
            geometry[layer+'_4326'] = geometry_issues(web, key)
            geometry[layer+'_simplified'] = geometry_issues(simplified_web, key)
            for suffix, export in [('source', frame), ('5070', metric), ('4326', web),
                                   ('simplified', simplified_web)]:
                export.to_parquet(temp/f'{layer}-{suffix}.parquet', index=False)
        if any(issues for key, issues in geometry.items() if not key.endswith('_source')):
            report['status'] = 'FAIL'
            write_json(out/'spatial-audit.json', report)
            raise ValueError('Visualization geometry failed validation; see spatial-audit.json')

        with spatial_connection(temp/'spatial.duckdb') as db:
            db.execute('CREATE SCHEMA geography')
            for layer, key in [('vtd', 'vtdkey'), ('county', 'county_fips')]:
                db.execute(f'CREATE TABLE geography.{layer} AS SELECT * FROM read_parquet(?)',
                           [str(temp/f'{layer}-5070.parquet')])
                db.execute(f'ALTER TABLE geography.{layer} ADD PRIMARY KEY (geography_vintage, {key})')
            write_json(temp/'provenance.json', provenance)
            db.execute('CREATE TABLE geography.provenance AS SELECT * FROM read_json_auto(?)',
                       [str(temp/'provenance.json')])
        write_json(temp/'spatial-audit.json', report)
        for path in sorted(temp.iterdir()):
            path.replace(out/path.name)
    print(f"{report['status']}: {report['feature_counts']}. Reports and exports: {out}")
    return report


def run_geo(root, command, strict=False):
    if command in {'download', 'sync'}:
        download(root/'geography'/VINTAGE)
    if command in {'build', 'sync'}:
        report = build(root)
        return int(strict and report['status'] != 'PASS')
    if command == 'validate':
        # Run the same analytical checks independently of published exports.
        return validate(root, strict)
    return 0


def validate(root, strict):
    out = root/'processed'/'geography'
    report = json.loads((out/'spatial-audit.json').read_text())
    if report['status'] == 'FAIL':
        print(f'FAIL: See {out / "spatial-audit.json"}')
        return 1
    report['geometry_issues'] = {}
    frames = {}
    for layer, key in [('vtd', 'vtdkey'), ('county', 'county_fips')]:
        frames[layer] = frame = gpd.read_parquet(out/f'{layer}-5070.parquet')
        if frame.crs != CRS.from_user_input(ANALYTICAL_CRS):
            raise ValueError(f'{layer} analytical export has unexpected CRS')
        report['geometry_issues'][layer+'_5070'] = geometry_issues(frame, key)
        for suffix in ('source', '4326', 'simplified'):
            derivative = gpd.read_parquet(out/f'{layer}-{suffix}.parquet')
            if not derivative[key].equals(frame[key]):
                raise ValueError(f'{layer}-{suffix} identifiers differ from analytical export')
            expected = (next(source['source_crs'] for source in report['sources'] if source['layer'] == layer)
                        if suffix == 'source' else WEB_CRS)
            if derivative.crs != CRS.from_user_input(expected):
                raise ValueError(f'{layer}-{suffix} has unexpected CRS')
            report['geometry_issues'][layer+'_'+suffix] = geometry_issues(derivative, key)
    with spatial_connection(out/'spatial.duckdb', read_only=True) as db:
        for layer in frames:
            count = db.execute(f'SELECT count(*) FROM geography.{layer} WHERE ST_IsValid(geometry)').fetchone()[0]
            if count != len(frames[layer]):
                raise ValueError(f'{layer} database feature count or geometry validity differs from export')
    if not any(issues for key, issues in report['geometry_issues'].items() if not key.endswith('_source')):
        report.update(topology(frames['vtd'], frames['county']))
    report['status'] = quality_status(report)
    write_json(out/'spatial-audit.json', report)
    print(f"{report['status']}: {out / 'spatial-audit.json'}")
    return int(report['status'] == 'FAIL' or (strict and report['status'] != 'PASS'))
