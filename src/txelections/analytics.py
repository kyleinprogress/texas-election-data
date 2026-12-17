"""Offline build, audit and export of the portable election analytical layer."""

import csv
import hashlib
import json
import platform
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import duckdb
import pyarrow as pa

from .analytical_metadata import load_metadata
from .analytical_metrics import VERSION, registry
from .cli import write_json

DATABASES = {
    'election_source': 'elections.duckdb',
    'geography_source': 'geography/spatial.duckdb',
    # The source stores views that refer to this catalog by name.
    'demographics': 'demographics/demographics.duckdb',
}
SNAPSHOTS = {
    'fact_turnout': 'SELECT * FROM election_source.main.turnout',
    'fact_candidate_result': 'SELECT * FROM election_source.main.results',
    'source_manifest': 'SELECT * FROM election_source.main.import_manifest',
    'geo_vtd': 'SELECT geography_vintage,vtdkey,county_fips,vtd,cntyvtd FROM geography_source.geography.vtd',
    'geo_county': 'SELECT geography_vintage,county_fips,name FROM geography_source.geography.county',
    'geo_provenance': 'SELECT * FROM geography_source.geography.provenance',
    'fact_population': 'SELECT * FROM demographics.demographics.observations',
    'population_baseline': '''SELECT p.*, d.observed_on FROM demographics.demographics.vtd_population_summary p
        CROSS JOIN (SELECT DISTINCT observed_on FROM demographics.demographics.datasets WHERE dataset='tlc-2020-vtd') d''',
    'dim_demographic_variable': 'SELECT * FROM demographics.demographics.variables',
    'demographic_quality': 'SELECT * FROM demographics.demographics.data_quality_flags',
}
EXPORTS = {
    'elections': ('dim_election','election_id,geography_vintage'),
    'contests': ('dim_contest','contest_id'),
    'candidates': ('dim_candidate','candidate_id'),
    'parties': ('dim_party','party_id'),
    'geographies': ('dim_geography','geography_vintage,geography_level,geography_id'),
    'vtd-election-summary': ('vtd_election_summary','election_id,geography_vintage,geography_id'),
    'county-election-summary': ('county_election_summary','election_id,geography_vintage,geography_id'),
    'statewide-election-summary': ('statewide_election_summary','election_id,geography_vintage'),
    'vtd-contest-results': ('vtd_contest_results','election_id,resource_id,geography_vintage,geography_id,source_column'),
    'county-contest-results': ('county_contest_results','election_id,resource_id,geography_vintage,geography_id,source_column'),
    'statewide-contest-results': ('statewide_contest_results','election_id,resource_id,geography_vintage,source_column'),
    'party-results': ('party_results','contest_id,party_id,geography_vintage,geography_level,geography_id'),
    'turnout-comparisons': ('turnout_change','comparison_id,geography_vintage,geography_level,geography_id'),
    'contest-comparisons': ('contest_change','baseline_contest,comparison_contest,party_id,geography_vintage,geography_level,geography_id'),
    'participation-decomposition': ('participation_decomposition','comparison_id,geography_vintage,geography_level,geography_id'),
    'demographic-context': ('demographic_context','election_id,geography_vintage,geography_level,geography_id'),
    'demographic-category-shares': ('demographic_category_shares','dataset,geography_vintage,geographic_id,variable'),
    'data-quality-flags': ('data_quality','flag_id'),
    'map-turnout-metrics': ('map_turnout_metrics','geography_vintage,geography_level,geography_id,election_id,comparison_id,metric_id'),
    'coverage-summary': ('coverage_summary','election_id,geography_vintage'),
}


def rows(db, sql, params=None):
    cursor = db.execute(sql, params or [])
    return [dict(zip([col[0] for col in cursor.description], row)) for row in cursor.fetchall()]


def table_from_rows(db, table, records, schema=None):
    incoming = pa.Table.from_pylist(records, schema=schema)
    db.register('analytics_incoming', incoming)
    try:
        db.execute(f'CREATE TABLE analytics.analytics.{table} AS SELECT * FROM analytics_incoming')
    finally:
        db.unregister('analytics_incoming')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def attach_sources(db, root):
    provenance = []
    for alias, relative in DATABASES.items():
        path = root/'processed'/relative
        if not path.is_file():
            raise ValueError(f'Missing published source: {path}. Build the corresponding source layer first.')
        # ATTACH uses literal paths in DuckDB. Double the quote delimiter.
        escaped = str(path.resolve()).replace("'", "''")
        db.execute(f"ATTACH '{escaped}' AS {alias} (READ_ONLY)")
        provenance.append(dict(source=alias, location=f'processed/{relative}', sha256=sha256(path)))
    return provenance


def audit_provenance(root, reports):
    locations = [
        ('audit/turnout-flags.csv', reports/'audit'/'turnout-flags.csv'),
        ('audit/reconciliation.csv', reports/'audit'/'reconciliation.csv'),
        ('audit/data-quality-report.json', reports/'audit'/'data-quality-report.json'),
        ('geography/spatial-audit.json', root/'processed'/'geography'/'spatial-audit.json'),
    ]
    return [dict(source=name, sha256=sha256(path) if path.is_file() else None) for name,path in locations]


def read_reference(path):
    with path.open(newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def load_official(db, reports):
    report = reports/'audit'/'reconciliation.csv'
    schema = pa.schema([
        ('election',pa.string()),('metric',pa.string()),('official',pa.int64()),
        ('source_url',pa.string()),('retrieved_at',pa.string()),('audit_status',pa.string()),
    ])
    official = [
        dict(election=r['election'], metric=r['metric'], official=int(r['official']),
             source_url=r['source_url'], retrieved_at=r['retrieved_at'], audit_status=r['status'])
        for r in read_reference(report) if r['official'] and r['retrieved_at']
    ] if report.is_file() else []
    table_from_rows(db, 'official_references', official, schema)
    db.execute('ALTER TABLE analytics.analytics.official_references ADD PRIMARY KEY(election,metric)')


def load_quality(db, root, reports):
    flags = []
    def add(source, kind, description, *, election=None, resource=None, vintage=None, vtdkey=None,
            county=None, metric_category=None, observed=None, reference=None, difference=None,
            status='WARN', severity='warning', explanation=None, source_url=None, version=None):
        affected = (election,resource,vintage,vtdkey,county)
        identity = json.dumps((source,kind,description,affected,observed,reference), default=str)
        flags.append(dict(flag_id=hashlib.sha256(identity.encode()).hexdigest(), source_report=source,
                          source_audit_id=kind, source_report_version=version, election_id=election,
                          resource_id=resource, geography_vintage=vintage, vtdkey=vtdkey,
                          county_fips=county, metric_category=metric_category, flag_type=kind,
                          status=status,severity=severity, observed_value=observed, reference_value=reference,
                          difference=difference,description=description,explanation=explanation,
                          resolution='open', source_url=source_url))
    def optional(path, name):
        if not path.exists():
            add(name, 'source_report_unavailable', 'Optional audit input unavailable', status='NOT_VERIFIED', severity='info')
            return None
        return path

    for r in rows(db, "SELECT * FROM analytics.analytics.source_manifest WHERE status<>'imported' ORDER BY election_id,resource_id"):
        add('import_manifest','missing_resource',r['resource_name'],election=r['election_id'],
            resource=r['resource_id'],metric_category='coverage',explanation=r['error_message'],source_url=r['source_url'])
    file = optional(reports/'audit'/'turnout-flags.csv', 'audit/turnout-flags.csv')
    if file:
        for r in read_reference(file):
            registration = r['flag']=='ballots_over_registration'
            add('audit/turnout-flags.csv',r['flag'],r['resource_name'],election=r['election'],
                resource=None if registration else r['resource_id'],vintage=r['vintage'],vtdkey=int(r['vtdkey']),
                county='48'+r['county'],metric_category='participation' if registration else 'contest',
                observed=int(r['observed']),reference=int(r['comparison']),difference=int(r['excess']),
                explanation='Audit raw TLC match: '+r['raw_confirmed'])
    file = optional(reports/'audit'/'data-quality-report.json', 'audit/data-quality-report.json')
    if file:
        audit = json.loads(file.read_text())
        for r in audit['checks']:
            if r['status'] not in {'PASS','NOT_APPLICABLE'}:
                add('audit/data-quality-report.json',r['check'],r['description'],election=r['election'],
                    observed=r.get('count'),status=r['status'],severity=r['severity'],version=str(audit['schema_version']))
    for r in rows(db, "SELECT * FROM analytics.analytics.official_references WHERE audit_status<>'PASS'"):
        suffix = r['metric'].partition(':')[2]
        resource = suffix.split('|',1)[0] if r['metric'].startswith(('contest:','candidate:')) else None
        county = '48'+suffix if r['metric'].startswith('county_') else None
        add('audit/reconciliation.csv', 'official_reference_difference', r['metric'],election=r['election'],
            resource=resource,county=county,reference=r['official'],source_url=r['source_url'],
            metric_category='official_reconciliation',explanation='See current analytical totals and the separate official reference')
    file = optional(root/'processed/geography/spatial-audit.json','geography/spatial-audit.json')
    if file:
        audit = json.loads(file.read_text())
        vintage = audit['vintage']
        for r in audit.get('geometry_repairs',{}).get('vtd',[]):
            add('geography/spatial-audit.json','source_geometry_repair',r['reason'],vintage=vintage,vtdkey=int(r['identifier']),
                metric_category='geometry',explanation=r['method'])
        for r in audit.get('vtd_outside_county',[]):
            add('geography/spatial-audit.json','county_containment_difference','VTD area outside assigned Census county',
                vintage=vintage,vtdkey=r['vtdkey'],county=r['county_fips'],metric_category='geometry',observed=r['outside_square_meters'])
        for r in audit.get('county_coverage',[]):
            if r['internal_gap_count']:
                add('geography/spatial-audit.json','candidate_internal_gap','Candidate internal coverage gaps',
                    vintage=vintage,county=r['county_fips'],metric_category='geometry',observed=r['internal_gap_count'])
    for r in rows(db,'SELECT * FROM analytics.analytics.demographic_quality'):
        add('demographics/data_quality_flags','demographic_source_flag',r['description'],vtdkey=r['vtdkey'],
            county=r['county_fips'],metric_category='demographic',status=r['status'],
            explanation=f"{r['source_label']} → {r['boundary_label']}" if r['source_label'] else None)
    schema = pa.schema([
        (name,pa.string()) for name in (
            'flag_id','source_report','source_audit_id','source_report_version','election_id','resource_id',
            'geography_vintage','county_fips','metric_category','flag_type','status','severity','description',
            'explanation','resolution','source_url')
    ]+ [('vtdkey',pa.int64()),('observed_value',pa.float64()),('reference_value',pa.float64()),('difference',pa.float64())])
    table_from_rows(db,'fact_quality_flag',list({r['flag_id']:r for r in flags}.values()),schema)


def snapshot(db):
    db.execute('CREATE SCHEMA analytics')
    for table, sql in SNAPSHOTS.items():
        db.execute(f'CREATE TABLE analytics.analytics.{table} AS {sql}')
    load_metadata(db)
    table_from_rows(db,'dim_metric',registry())
    db.execute('ALTER TABLE analytics.analytics.dim_metric ADD PRIMARY KEY(metric_id)')


def validate(db):
    checks = []

    def check(name, sql):
        try:
            n = db.execute(sql).fetchone()[0]
            checks.append(dict(check=name,status='FAIL' if n else 'PASS',affected=n))
        except duckdb.Error as exc:
            checks.append(dict(check=name,status='FAIL',error=str(exc)))

    for table, key in {
        'fact_turnout':'package,vintage,vtdkey', 'fact_candidate_result':'package,vintage,vtdkey,resource_id,source_column',
        'dim_geography':'geography_vintage,geography_level,geography_id', 'dim_candidate':'candidate_id',
        'dim_contest':'contest_id', 'dim_comparison':'comparison_id,geography_vintage',
        'dim_contest_comparison':'baseline_contest,comparison_contest,geography_vintage',
        'fact_quality_flag':'flag_id','population_baseline':'geography_vintage,vtdkey',
        'fact_population':'dataset,geographic_type,geography_vintage,geographic_id,variable',
        'dim_party':'party_id','dim_metric':'metric_id',
    }.items():
        check(table+'_unique',f'SELECT count(*) FROM (SELECT {key} FROM analytics.analytics.{table} GROUP BY ALL HAVING count(*)>1)')
    for table in ('fact_turnout','fact_candidate_result'):
        check(table+'_geography',f'''SELECT count(*) FROM analytics.analytics.{table} f
            ANTI JOIN analytics.analytics.geo_vtd g ON f.vintage=g.geography_vintage
              AND f.vtdkey=g.vtdkey AND f.cntyvtd=g.cntyvtd''')
    check('publication_presence', '''SELECT count(*) FROM (VALUES
        ((SELECT count(*) FROM analytics.analytics.fact_turnout)),
        ((SELECT count(*) FROM analytics.analytics.fact_candidate_result)),
        ((SELECT count(*) FROM analytics.analytics.geo_vtd)),
        ((SELECT count(*) FROM analytics.analytics.geo_county))) v(n) WHERE n=0''')
    check('county_geography', '''SELECT count(*) FROM analytics.analytics.geo_vtd
        ANTI JOIN analytics.analytics.geo_county USING(geography_vintage,county_fips)''')
    check('contest_candidate_reference', '''SELECT count(*) FROM analytics.analytics.dim_candidate
        ANTI JOIN analytics.analytics.dim_contest USING(election_id,resource_id)''')
    check('source_resource_counts', '''WITH counts AS (
        SELECT package AS election_id,resource_id,count(*) AS n FROM (
            SELECT package,resource_id FROM analytics.analytics.fact_turnout
            UNION ALL SELECT package,resource_id FROM analytics.analytics.fact_candidate_result
        ) GROUP BY ALL
    ) SELECT count(*) FROM counts c FULL JOIN analytics.analytics.source_manifest m USING(election_id,resource_id)
      WHERE m.election_id IS NULL OR (m.status='imported' AND c.n IS DISTINCT FROM m.row_count)
         OR (m.status<>'imported' AND c.n IS NOT NULL)''')
    check('demographic_coverage','''SELECT count(*) FROM analytics.analytics.geo_vtd g
        FULL JOIN analytics.analytics.population_baseline p USING(geography_vintage,vtdkey,county_fips)
        WHERE g.vtdkey IS NULL OR p.vtdkey IS NULL OR p.observed_on IS NULL''')
    check('missing_demographic_metadata','''SELECT count(*) FROM analytics.analytics.fact_population
        WHERE variable IS NULL OR universe IS NULL OR observed_on IS NULL OR sha256 IS NULL''')
    check('participation_join_cardinality','''SELECT abs(
        (SELECT count(*) FROM analytics.analytics.fact_turnout)-(SELECT count(*) FROM analytics.analytics.vtd_election_summary))''')
    check('candidate_join_cardinality','''SELECT abs(
        (SELECT count(*) FROM analytics.analytics.fact_candidate_result)-(SELECT count(*) FROM analytics.analytics.vtd_contest_results))''')
    check('turnout_formula','''SELECT count(*) FROM analytics.analytics.participation
        WHERE turnout_rate IS DISTINCT FROM ballots_cast::DOUBLE/nullif(registered_voters,0)
           OR nonvoter_count IS DISTINCT FROM registered_voters-ballots_cast''')
    check('county_weighted_totals','''WITH expected AS (
        SELECT election_id,geography_vintage,county_fips,
               CASE WHEN count(registered_voters)=count(*) THEN sum(registered_voters) END AS r,
               CASE WHEN count(ballots_cast)=count(*) THEN sum(ballots_cast) END AS b
        FROM analytics.analytics.vtd_election_summary GROUP BY ALL
    ) SELECT count(*) FROM expected e FULL JOIN analytics.analytics.county_election_summary a
      USING(election_id,geography_vintage,county_fips)
    WHERE e.election_id IS NULL OR a.election_id IS NULL
       OR e.r IS DISTINCT FROM a.registered_voters OR e.b IS DISTINCT FROM a.ballots_cast''')
    check('state_weighted_totals','''WITH expected AS (
        SELECT package AS election_id,vintage AS geography_vintage,
               CASE WHEN count(registered)=count(*) THEN sum(registered) END AS r,
               CASE WHEN count(ballots)=count(*) THEN sum(ballots) END AS b
        FROM analytics.analytics.fact_turnout GROUP BY ALL
    ) SELECT count(*) FROM expected e FULL JOIN analytics.analytics.statewide_election_summary a USING(election_id,geography_vintage)
    WHERE e.election_id IS NULL OR a.election_id IS NULL OR e.r IS DISTINCT FROM a.registered_voters
       OR e.b IS DISTINCT FROM a.ballots_cast''')
    check('candidate_vote_share','''SELECT count(*) FROM analytics.analytics.candidate_totals
        WHERE candidate_vote_share IS DISTINCT FROM candidate_votes::DOUBLE/nullif(contest_votes,0)''')
    check('party_references','''SELECT count(*) FROM analytics.analytics.dim_candidate c
        ANTI JOIN analytics.analytics.dim_party p USING(party_id) WHERE c.party_id IS NOT NULL''')
    check('write_in_party','SELECT count(*) FROM analytics.analytics.dim_candidate WHERE write_in AND party_id IS NOT NULL')
    check('vote_share_sum','''SELECT count(*) FROM (
        SELECT election_id,resource_id,geography_vintage,geography_level,geography_id,
           sum(candidate_vote_share) AS share,count(candidate_vote_share) AS present,count(*) AS candidates
        FROM analytics.analytics.candidate_totals GROUP BY ALL
    ) WHERE candidates=present AND abs(share-1)>1e-9''')
    check('party_share_formula','''SELECT count(*) FROM analytics.analytics.party_results
        WHERE party_vote_share IS DISTINCT FROM party_votes::DOUBLE/nullif(contest_votes,0)''')
    check('participation_comparisons','''SELECT count(*) FROM analytics.analytics.turnout_change
        WHERE turnout_change_pp IS DISTINCT FROM
           CASE WHEN eligible THEN 100*(comparison_turnout-baseline_turnout) END
        OR registration_change_pct IS DISTINCT FROM
           100*(registration_change_count::DOUBLE/nullif(baseline_registered,0))''')
    check('decomposition','''SELECT count(*) FROM analytics.analytics.participation_decomposition
        WHERE abs(residual)>1e-6 OR (eligible AND baseline_turnout IS NOT NULL
            AND comparison_turnout IS NOT NULL AND residual IS NULL)''')
    check('comparison_order','''SELECT count(*) FROM analytics.analytics.dim_comparison c
        JOIN analytics.analytics.dim_election a ON c.baseline_election=a.election_id AND c.geography_vintage=a.geography_vintage
        JOIN analytics.analytics.dim_election b ON c.comparison_election=b.election_id AND c.geography_vintage=b.geography_vintage
        WHERE a.election_date>=b.election_date''')
    for table, source_query in SNAPSHOTS.items():
        check('source_exact_'+table,f'''WITH source AS ({source_query}),
          snapshot AS (SELECT * FROM analytics.analytics.{table})
          SELECT (SELECT count(*) FROM (SELECT * FROM source EXCEPT ALL SELECT * FROM snapshot))+
                 (SELECT count(*) FROM (SELECT * FROM snapshot EXCEPT ALL SELECT * FROM source))''')
    return checks


def export(db, output):
    output.mkdir(parents=True, exist_ok=True)
    exports = []
    with TemporaryDirectory(dir=output) as directory:
        temp = Path(directory)
        for name, (table, order) in EXPORTS.items():
            path = temp/f'{name}.parquet'
            sql = f'SELECT *,{VERSION} AS metric_definition_version FROM analytics.analytics.{table}'
            db.execute(f'COPY ({sql} ORDER BY {order}) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)', [str(path)])
            count = db.execute('SELECT count(*) FROM read_parquet(?)', [str(path)]).fetchone()[0]
            schema = rows(db, 'DESCRIBE SELECT * FROM read_parquet(?)', [str(path)])
            exports.append(dict(file=path.name,rows=count,bytes=path.stat().st_size,sha256=sha256(path),
                                columns=[dict(name=col['column_name'],type=col['column_type']) for col in schema]))
        for path in sorted(temp.iterdir()):
            path.replace(output/path.name)
    return exports


def benchmark(db):
    prefix = 'analytics.analytics.'
    latest = db.execute(f'SELECT election_id FROM {prefix}dim_election ORDER BY election_date DESC NULLS LAST,election_id DESC LIMIT 1').fetchone()[0]
    pair = db.execute(f'SELECT comparison_id FROM {prefix}dim_comparison ORDER BY same_cycle DESC,comparison_election DESC,baseline_election LIMIT 1').fetchone()
    contest = db.execute(f"SELECT contest_id FROM {prefix}dim_contest ORDER BY (office_id='president') DESC,election_id DESC,reporting_vtds DESC,contest_id LIMIT 1").fetchone()
    flagged = db.execute(f'SELECT vtdkey,county_fips FROM {prefix}data_quality WHERE vtdkey IS NOT NULL AND county_fips IS NOT NULL ORDER BY flag_id LIMIT 1').fetchone()
    vtd, county = flagged or db.execute(f'SELECT vtdkey,county_fips FROM {prefix}geo_vtd ORDER BY vtdkey LIMIT 1').fetchone()
    queries = [
        ('statewide turnout','statewide_election_summary','true',[],250),
        ('county turnout change','turnout_change',"geography_level='county' AND comparison_id=?", [pair[0] if pair else None],500),
        ('VTD turnout map','vtd_election_summary','election_id=?',[latest],1000),
        ('VTD turnout change','turnout_change',"geography_level='vtd' AND comparison_id=?", [pair[0] if pair else None],1000),
        ('statewide candidate totals','statewide_contest_results','contest_id=?',[contest[0] if contest else None],250),
        ('VTD candidate shares','vtd_contest_results','contest_id=?',[contest[0] if contest else None],1000),
        ('county VTD drilldown','vtd_election_summary','election_id=? AND county_fips=?',[latest,county],500),
        ('single VTD history','vtd_election_summary','vtdkey=?',[vtd],250),
        ('demographic context','demographic_context',"geography_level='vtd' AND election_id=?",[latest],1000),
        ('quality lookup','data_quality','vtdkey=? OR county_fips=?',[vtd,county],250),
    ]
    measurements = []
    for name, view, predicate, params, target in queries:
        sql = f'SELECT * FROM {prefix}{view} WHERE {predicate}'
        times = []
        for _ in range(3):
            start = perf_counter()
            data = db.execute(sql, params).to_arrow_table()
            times.append(round((perf_counter()-start)*1000,3))
        measurements.append(dict(query=name,view=view,parameters=params,first_ms=times[0],
                                 best_warm_ms=min(times[1:]),rows=data.num_rows,
                                 approximate_bytes=data.nbytes,target_ms=target))
    return measurements


def report_data(db, checks, provenance):
    prefix = 'analytics.analytics.'
    result = dict(schema_version=1, metric_version=VERSION,
                  status='FAIL' if any(row['status']=='FAIL' for row in checks) else 'PASS',
                  checks=checks,sources=provenance)
    queries = {
        'coverage':f'SELECT * FROM {prefix}coverage_summary ORDER BY election_id,geography_vintage',
        'metrics':f'SELECT * FROM {prefix}dim_metric ORDER BY metric_id',
        'contests':f'SELECT * FROM {prefix}dim_contest ORDER BY contest_id',
        'comparisons':f'SELECT * FROM {prefix}dim_comparison ORDER BY comparison_id,geography_vintage',
        'contest_comparisons':f'SELECT * FROM {prefix}dim_contest_comparison ORDER BY baseline_contest,comparison_contest,geography_vintage',
        'quality':f'SELECT source_report,flag_type,status,severity,count(*) AS flags FROM {prefix}data_quality GROUP BY ALL ORDER BY ALL',
        'official':f'''SELECT election_id,geography_vintage,registered_voters,official_registered_voters,registration_difference,
            ballots_cast,official_ballots_cast,ballot_difference,reconciliation_status,
            official_registration_source,official_ballots_source,official_registration_retrieved_at,official_ballots_retrieved_at
            FROM {prefix}statewide_election_summary ORDER BY election_id,geography_vintage''',
    }
    for key, sql in queries.items():
        result[key] = rows(db, sql)
    result['facts'] = {table:db.execute(f'SELECT count(*) FROM {prefix}{table}').fetchone()[0]
                       for table in ('fact_turnout','fact_candidate_result','fact_contest_result','fact_population',
                                     'geo_vtd','geo_county','dim_candidate','dim_contest','fact_quality_flag')}
    result['verified_party_candidates'] = db.execute(
        f'SELECT count(*) FROM {prefix}dim_candidate WHERE party_id IS NOT NULL').fetchone()[0]
    return result


def write_report(output, report):
    output.mkdir(parents=True, exist_ok=True)
    encoded = json.loads(json.dumps(report, default=str, allow_nan=False))
    write_json(output/'analytical-data-report.json', encoded)
    sections = {
        'metric-inventory':'metrics','contest-catalog':'contests','available-comparisons':'comparisons',
        'contest-comparisons':'contest_comparisons','coverage-summary':'coverage','source-reconciliation':'official',
        'quality-summary':'quality','performance-benchmarks':'benchmarks','export-inventory':'exports',
        'metadata-issues':'metadata_issues',
    }
    encoded['metadata_issues'] = [row for row in encoded.get('contests', [])
                                  if row['metadata_status']!='verified' or row['source_title_count']!=1]
    for filename, key in sections.items():
        records = encoded.get(key, [])
        fieldnames = list(dict.fromkeys(name for row in records for name in row)) or ['status']
        with (output/f'{filename}.csv').open('w', newline='', encoding='utf-8') as stream:
            writer = csv.DictWriter(stream, fieldnames,lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
    lines = ['# Unified analytical data audit','',
             f"Structural validation: **{report['status']}**. Source warnings remain queryable.",
             '', '## Source facts and dimensions','']
    lines.extend(f'- {key}: {value:,}' for key,value in report.get('facts',{}).items())
    lines += ['', '## Reconciliation and coverage','']
    for row in report.get('coverage',[]):
        lines.append(f"- {row['election_id']}: {row['reporting_vtds']}/{row['expected_vtds']} VTDs, "
                     f"{row['imported_resources']}/{row['published_resources']} imported resources.")
    for row in report.get('official',[]):
        lines.append(f"- {row['election_id']}: TLC minus official reported turnout {row['ballot_difference']}; "
                     f"{row['reconciliation_status']}.")
    lines += ['', '## Metrics, comparisons and warnings','',
              f"{len(report.get('metrics',[]))} metrics, {len(report.get('comparisons',[]))} participation pairs, "
              f"{len(report.get('contest_comparisons',[]))} reviewed contest pairs, "
              f"{report.get('verified_party_candidates',0)} verified party assignments.",
              'Source-specific warnings remain in the quality table. Participation and contest summaries expose '
              'scoped outlier counts; neither geometry repairs nor demographic label warnings change vote totals.',
              '', 'Demographic counts describe April 1, 2020 on TLC 2024 VTDs. Unknown candidate parties, '
              'district equivalence and selection rules remain unverified. No estimates of individual behavior are made.',
              '', '## Validation checks and performance','']
    lines.extend(f"- {row['status']} · {row['check']}" for row in report['checks'])
    lines += ['', '| Query | First run ms | Best warm ms | Rows |','|---|---:|---:|---:|']
    lines.extend(f"| {row['query']} | {row['first_ms']} | {row['best_warm_ms']} | {row['rows']} |"
                 for row in report.get('benchmarks',[]))
    lines += ['', f"Exported {len(report.get('exports',[]))} Parquet files. "
              'Sizes and schemas are in the export inventory.',
              '', 'The layer is intended for descriptive exploration. Review metric eligibility, source provenance '
              'and coverage before presenting figures as comparable.']
    (output/'analytical-data-report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')


def build(root, reports, output, do_export):
    out = root/'processed'/'analytics'
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as directory:
        staging = Path(directory)
        database = staging/'analytics.duckdb'
        with duckdb.connect(str(database)) as db:
            provenance = attach_sources(db,root)
            snapshot(db)
            load_official(db,reports)
            load_quality(db,root,reports)
            db.execute(Path(__file__).with_name('analytics.sql').read_text())
            checks = validate(db)
            report = report_data(db,checks,provenance)
            if report['status']=='FAIL':
                write_report(output,report)
                raise ValueError('Analytical validation failed; previous published outputs preserved')
            if do_export:
                report['exports'] = export(db,staging/'exports')
                report['benchmarks'] = benchmark(db)
            else:
                report['exports'] = []
        report['audit_inputs'] = audit_provenance(root,reports)
        report['database_bytes'] = database.stat().st_size
        report['environment'] = dict(os=platform.platform(),machine=platform.machine(),duckdb=duckdb.__version__)
        write_json(staging/'metric-registry.json',registry())
        write_json(staging/'provenance.json',dict(databases=provenance,audit_inputs=report['audit_inputs']))
        write_json(staging/'manifest.json',{k:report[k] for k in ('schema_version','metric_version','facts','exports','status')})
        write_json(staging/'validation.json',json.loads(json.dumps(report,default=str)))
        write_report(output,report)
        for path in sorted(staging.iterdir()):
            if path.is_dir():
                target = out/path.name
                target.mkdir(exist_ok=True)
                for file in sorted(path.iterdir()):
                    file.replace(target/file.name)
            else:
                path.replace(out/path.name)
    return report


def run(root, action, reports, output, strict):
    out = root/'processed'/'analytics'
    if action in {'build','sync'}:
        report = build(root,reports,output,action=='sync')
        print(f"{report['status']}: {out / 'analytics.duckdb'}")
        return 0
    if action=='metrics':
        print(json.dumps(registry(),indent=2))
        return 0
    database = out/'analytics.duckdb'
    if not database.exists():
        raise ValueError(f'Missing {database}. Run analytics build first.')
    report = json.loads((out/'validation.json').read_text())
    with duckdb.connect(str(database),read_only=True) as db:
        if action=='comparisons':
            print(json.dumps(dict(participation=report['comparisons'],contests=report['contest_comparisons']),indent=2,default=str))
        elif action=='status':
            print(json.dumps(dict(status=report['status'],facts=report['facts'],coverage=report['coverage']),indent=2,default=str))
        elif action=='benchmark':
            report['benchmarks'] = benchmark(db)
        elif action=='export':
            report['exports'] = export(db,out/'exports')
        elif action=='validate':
            sources = attach_sources(db,root)
            report['checks'] = validate(db)
            if sources != report['sources']:
                report['checks'].append(dict(check='source_provenance',status='FAIL',error='Source fingerprints changed since build'))
            if strict:
                if report.get('audit_inputs') != audit_provenance(root,reports):
                    report['checks'].append(dict(check='audit_fingerprints',status='FAIL',
                                                 error='Audit inputs changed since build'))
                for artifact in report.get('exports', []):
                    path = out/'exports'/artifact['file']
                    if not path.is_file() or sha256(path) != artifact['sha256']:
                        report['checks'].append(dict(check='export_fingerprint',status='FAIL',error=artifact['file']))
            report['status'] = 'FAIL' if any(c['status']=='FAIL' for c in report['checks']) else 'PASS'
    if action in {'validate','export','benchmark'}:
        write_report(output,report)
        print(f"{report['status']}: reports in {output}")
        if action=='export':
            write_json(out/'manifest.json',{k:report[k] for k in ('schema_version','metric_version','facts','exports','status')})
        write_json(out/'validation.json',report)
    return int(report['status']=='FAIL')
