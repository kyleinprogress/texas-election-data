"""Read-only checks of published election data and cached reference totals."""

import csv
import json
import re
from collections import Counter
from datetime import datetime, timezone
from itertools import pairwise

import duckdb

TLC = 'https://data.capitol.texas.gov/topic/about/elections'
SOS = 'https://elections.sos.state.tx.us/index.htm'
STATEWIDE = re.compile(
    r'^(president|u\.?s\.? senator|governor|lieutenant governor|lt\.? governor|attorney general|'
    r'comptroller|commissioner of|railroad commissioner|.*supreme court|court of criminal appeals)',
    re.I,
)
LOCAL = re.compile(r'county|j\.\s*p\.|justice of the peace|district judge|constable|sheriff', re.I)


def query(db, sql, *params):
    cursor = db.execute(sql, params)
    keys = [column[0] for column in cursor.description]
    return [dict(zip(keys, row)) for row in cursor.fetchall()]


def finding(election, check, description, status, severity='info', **details):
    return dict(election=election, check=check, description=description,
                status=status, severity=severity, **details)


def findings(db, election, tables):
    schema = {
        'turnout': ('registered, ballots', ''),
        'results': ('votes', ', resource_id, source_column'),
    }
    for table, (counts, extra_key) in schema.items():
        base = f'SELECT * FROM {table} WHERE package = ?'
        key = f'vintage, vtdkey{extra_key}'
        checks = [
            ('duplicate_key', 'Rows sharing an import key', 'critical',
             f'SELECT *, count(*) OVER (PARTITION BY {key}) AS copies FROM source', 'copies > 1'),
            ('missing_identifier', 'Missing geographic or resource identifiers', 'critical',
             'SELECT * FROM source',
             "vtdkey IS NULL OR nullif(trim(cntyvtd),'') IS NULL OR nullif(trim(vintage),'') IS NULL "
             "OR nullif(trim(resource_id),'') IS NULL"),
            ('malformed_vtd', 'Malformed VTD text or lost county padding', 'critical',
             'SELECT * FROM source', "NOT regexp_full_match(cntyvtd, '[0-9]{3}[A-Za-z0-9/-]{4,5}')"),
            ('county_fips', 'Invalid Texas county FIPS suffix', 'critical', 'SELECT * FROM source',
             'try_cast(left(cntyvtd,3) AS INTEGER) NOT BETWEEN 1 AND 507 '
             'OR try_cast(left(cntyvtd,3) AS INTEGER) % 2 = 0'),
            ('invalid_count', 'Negative or noninteger counts', 'critical', 'SELECT * FROM source',
             ' OR '.join(f'{c} < 0 OR {c} != trunc({c})' for c in counts.split(', '))),
            ('null_count', 'Missing counts retained from the source', 'warning', 'SELECT * FROM source',
             ' OR '.join(f'{c} IS NULL' for c in counts.split(', '))),
            ('vtd_mapping', 'VTDKEY mapped to multiple CNTYVTD values within a vintage', 'critical',
             'SELECT vintage, vtdkey, count(DISTINCT cntyvtd) AS codes FROM source GROUP BY ALL',
             'codes > 1'),
        ]
        if table == 'turnout':
            checks.extend([
                ('over_registration', 'Ballots exceed registration', 'warning', 'SELECT * FROM source', 'ballots > registered'),
                ('zero_counts', 'Zero registration or turnout', 'warning', 'SELECT * FROM source', 'registered = 0 OR ballots = 0'),
                ('high_turnout', 'Turnout above 95% of registration', 'warning', 'SELECT * FROM source', 'registered > 0 AND ballots > .95 * registered'),
            ])
        else:
            checks.extend([
                ('missing_contest_metadata', 'Missing contest or source column identifiers', 'critical',
                 'SELECT * FROM source', "coalesce(trim(contest),'') = '' OR coalesce(trim(source_column),'') = '' "
                 "OR coalesce(trim(election_code),'') = '' OR coalesce(trim(office_raw),'') = ''"),
                ('source_column', 'Source tokens disagree with normalized metadata', 'warning', 'SELECT * FROM source',
                 "NOT regexp_full_match(source_column, '.+?_[0-9]{2}[A-Za-z0-9]+_.+') OR "
                 "regexp_extract(source_column, '^(.+?)_([0-9]{2}[A-Za-z0-9]+)_(.+)$', 1) "
                 "IS DISTINCT FROM concat(candidate_label,candidate_code) OR "
                 "regexp_extract(source_column, '^(.+?)_([0-9]{2}[A-Za-z0-9]+)_(.+)$', 2) "
                 "IS DISTINCT FROM election_code OR "
                 "regexp_extract(source_column, '^(.+?)_([0-9]{2}[A-Za-z0-9]+)_(.+)$', 3) "
                 "IS DISTINCT FROM office_raw"),
                ('contest_name_collision', 'Contest names shared by multiple resources', 'warning',
                 'SELECT contest, count(DISTINCT resource_id) AS resources FROM source GROUP BY contest', 'resources > 1'),
                ('candidate_label_collision', 'Candidate labels shared by multiple source columns in a contest', 'warning',
                 'SELECT resource_id, candidate_label, count(DISTINCT source_column) AS options FROM source GROUP BY ALL',
                 'options > 1'),
                ('turnout_match', 'Result rows without matching turnout geography', 'warning',
                 'SELECT r.* FROM source r ANTI JOIN turnout t USING (package,vintage,vtdkey,cntyvtd)', 'true'),
                ('contest_over_turnout', 'Contest-VTD vote totals exceeding linked ballots', 'warning',
                 'SELECT r.vintage,r.vtdkey,r.resource_id, sum(r.votes) AS total, max(t.ballots) AS ballots '
                 'FROM source r JOIN turnout t USING (package,vintage,vtdkey,cntyvtd) GROUP BY ALL', 'total > ballots'),
            ])
        if 'import_manifest' in tables:
            checks.append(('orphan_resource', 'Records without an imported resource in the manifest', 'critical',
                           "SELECT s.* FROM source s ANTI JOIN import_manifest m ON s.package=m.election_id "
                           "AND s.resource_id=m.resource_id AND m.status='imported'", 'true'))
        if table == 'results':
            checks.append(('candidate_over_total', 'Candidate votes exceed summed contest votes', 'warning',
                           'SELECT *, sum(votes) OVER (PARTITION BY vintage,vtdkey,resource_id) AS total FROM source',
                           'votes > total'))
        for name, description, severity, derived, predicate in checks:
            check = f'{table}.{name}'
            try:
                sql = f'WITH source AS ({base}), affected AS ({derived}) SELECT * FROM affected WHERE {predicate}'
                count = query(db, f'SELECT count(*) AS n FROM ({sql})', election)[0]['n']
                examples = query(db, f'SELECT * FROM ({sql}) ORDER BY ALL LIMIT 3', election) if count else []
                status = ('FAIL' if severity == 'critical' else 'WARN') if count else 'PASS'
                yield finding(election, check, description, status, severity, count=count, examples=examples,
                              expected=0, observed=count,
                              remediation='Compare affected identifiers and counts with source resources.' if count else None)
            except duckdb.Error as exc:
                yield finding(election, check, description, 'NOT_VERIFIED', severity, error=str(exc))


def compare(db, earlier, later):
    rows = query(db, '''
        WITH ids AS (SELECT DISTINCT package,vintage,vtdkey,cntyvtd FROM turnout WHERE package IN (?, ?)),
        a AS (SELECT * FROM ids WHERE package=?), b AS (SELECT * FROM ids WHERE package=?)
        SELECT count(*) FILTER (WHERE a.package IS NOT NULL AND b.package IS NOT NULL) AS matching_pairs,
               count(*) FILTER (WHERE a.package IS NULL) AS added_pairs,
               count(*) FILTER (WHERE b.package IS NULL) AS removed_pairs
        FROM a FULL JOIN b USING (vintage,vtdkey,cntyvtd)
    ''', earlier, later, earlier, later)[0]
    changes = query(db, '''
        SELECT count(DISTINCT (a.vintage,a.vtdkey)) FILTER (WHERE a.vtdkey=b.vtdkey) AS changed_key_mappings,
               count(DISTINCT (a.vintage,a.cntyvtd)) FILTER (WHERE a.cntyvtd=b.cntyvtd) AS changed_code_mappings
        FROM turnout a JOIN turnout b ON a.vintage=b.vintage
        AND ((a.vtdkey=b.vtdkey AND a.cntyvtd<>b.cntyvtd) OR (a.cntyvtd=b.cntyvtd AND a.vtdkey<>b.vtdkey))
        WHERE a.package=? AND b.package=?
    ''', earlier, later)[0]
    return dict(earlier=earlier, later=later, **rows, **changes)


def write_reports(out, report):
    out.mkdir(parents=True, exist_ok=True)
    (out/'data-quality-report.json').write_text(json.dumps(report, indent=2, default=str, allow_nan=False)+'\n')
    exports = {
        'election-summary': ('elections', 'election'),
        'failed-resources': ('failed_resources', 'election,resource_id,resource_name,source_url,error_message,impact'),
        'integrity-issues': ('checks', 'election,check,status,severity,count'),
        'reconciliation': ('reconciliation', 'election,metric,status,official,imported,difference,percent_difference,source_url,retrieved_at'),
        'geography-comparison': ('geography', 'earlier,later,matching_pairs,added_pairs,removed_pairs'),
        'county-turnout': ('county_turnout', 'election,county,registered,ballots,turnout_pct'),
        'source-comparison': ('source_comparison', 'election,resource_id,status,raw_rows,published_rows,raw_only,published_only'),
        'turnout-flags': ('turnout_flags', 'election,flag,county,vtdkey,cntyvtd,excess,raw_confirmed'),
        'outlier-summary': ('outlier_summary', 'election,flag,records,excess,maximum,one_to_three,raw_confirmed,recurring_vtds'),
        'outlier-counties': ('outlier_counties', 'election,flag,county,records,excess'),
        'statewide-contests': ('statewide_contests', 'election,contest,votes,ballots_minus_votes'),
    }
    for name, (key, defaults) in exports.items():
        if key not in report:
            continue
        rows = report[key]
        fields = list(dict.fromkeys(defaults.split(',') + [field for row in rows for field in row]))
        with (out/f'{name}.csv').open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fields, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)

    totals = Counter(check['status'] for check in report['checks'])
    lines = ['# Texas election data quality audit', '',
             f"Audited {len(report['elections'])} elections. Check outcomes: {dict(sorted(totals.items()))}.",
             '', '## Coverage and turnout', '',
             '| Election | Imported / published resources | Records | Counties | VTDs | Contests | Options | Registered | Ballots | Weighted turnout % |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for e in report['elections']:
        lines.append(f"| {e['election']} | {e.get('imported')}/{e.get('published')} | {e.get('records')} | "
                     f"{e.get('counties')} | {e.get('vtds')} | {e.get('contests')} | {e.get('options')} | "
                     f"{e.get('registered')} | {e.get('ballots')} | {e.get('turnout_pct')} |")
    lines.extend(['', 'County figures and statewide ballot-minus-vote differences are in the supporting CSVs.',
                  '', '## Missing and failed resources', ''])
    lines.extend(f"- {r['election']} · {r['resource_name']} · {r['impact']} · {r['error_message']}"
                 for r in report['failed_resources'])
    lines.extend(['', '## Integrity and candidate metadata', ''])
    lines.extend(f"- {c['election'] or 'Database'} · **{c['status']}** · {c['description']} "
                 f"({c.get('count', c.get('error', 'see JSON'))})"
                 for c in report['checks'] if c['status'] != 'PASS')
    if 'source_comparison' in report:
        counts = Counter(r['status'] for r in report['source_comparison'])
        lines.extend(['', '## Raw TLC comparison', '',
                      f'Checksum and record comparison outcomes: {dict(sorted(counts.items()))}.',
                      'See turnout-flags.csv for affected VTDs and outlier-counties.csv for concentration.'])
        lines.extend(f"- {r['election']} · {r['flag']} · {r['records']} flags, {r['excess']} summed excess, "
                     f"maximum {r['maximum']}, {r['one_to_three']} of size 1–3, "
                     f"{r['raw_confirmed']} confirmed in raw files."
                     for r in report['outlier_summary'])
        lines.extend(['', 'Contest excesses sum across contest/VTD pairs and are not unique ballots.'])
    lines.extend(['', '## Official reconciliation', ''])
    lines.extend(f"- {r['election']} · {str(r.get('contest') or r['metric']).replace('|', ' / ')} · {r['status']} · "
                 f"official {r.get('official')}, imported {r.get('imported')}, "
                 f"absolute difference {r.get('difference')} · {r.get('source_url', SOS)}"
                 for r in report['reconciliation'])
    lines.extend(['', '## Geographic consistency', '',
                  f'The [TLC directory]({TLC}) describes its election data as reported on 2024 general VTDs. '
                  'The summary records stored vintage labels. Pair counts compare turnout mappings within vintage. '
                  'Matching identifiers do not establish identical physical boundaries. Confirm boundaries with the matching shapefile.',
                  ''])
    lines.extend(f"- {g['earlier']} → {g['later']}: {g['matching_pairs']} matching, "
                 f"{g['added_pairs']} added, {g['removed_pairs']} removed, "
                 f"{g['changed_key_mappings']} changed key mappings." for g in report['geography'])
    critical = sum(c['status'] == 'FAIL' and c['severity'] == 'critical' for c in report['checks'])
    lines.extend(['', '## Limitations and readiness', '',
                  f'Critical integrity and coverage failures: {critical}. '
                  'Use these results for exploratory analysis after reviewing warnings. '
                  'Resolve reference discrepancies before using TLC aggregates as official totals.',
                  '',
                  'Candidate and party tokens are provisional. W denotes write-in. Retain source columns when matching '
                  'candidates, propositions, districts and similarly named local contests. The exact unit of the TED '
                  'Spanish surname turnout field remains unverified. No derived statistics use this field.',
                  '', '1. Investigate critical integrity findings and retry unavailable resources.',
                  '2. Review turnout anomalies and reconcile remaining certified contest totals before publication.',
                  '3. Verify resource geography and boundaries before any geospatial joins.'])
    (out/'data-quality-report.md').write_text('\n'.join(lines)+'\n')


def reconcile(db, out, summary, contests, enabled):
    election = summary['election']
    path = out/'references'/'official-totals.csv'
    references = {}
    if enabled and path.exists():
        with path.open(newline='') as stream:
            for ref in csv.DictReader(stream):
                if ref['election'] != election:
                    continue
                metric = ref['metric']
                if metric in references:
                    raise ValueError(f'Duplicate official reference for {election}: {metric}')
                references[metric] = ref
    observed = {metric: summary.get(metric) for metric in ('registered', 'ballots')}
    observed.update({f"contest:{c['resource_id']}": c['votes'] if not c['null_votes'] else None for c in contests})
    for metric in references:
        kind, _, key = metric.partition(':')
        if kind == 'candidate' and '|' in key:
            resource, column = key.split('|', 1)
            observed[metric] = query(db, """
                SELECT CASE WHEN count(*) = count(votes) THEN sum(votes) END AS total
                FROM results WHERE package=? AND resource_id=? AND source_column=?
            """, election, resource, column)[0]['total']
        elif kind in {'county_registered', 'county_ballots'}:
            field = 'registered' if kind == 'county_registered' else 'ballots'
            observed[metric] = query(db, f"""
                SELECT CASE WHEN count(*) = count({field}) THEN sum({field}) END AS total
                FROM turnout WHERE package=? AND left(cntyvtd,3)=?
            """, election, key)[0]['total']
        else:
            observed.setdefault(metric, None)
    for metric, imported in observed.items():
        ref = references.get(metric)
        if ref is None:
            yield dict(election=election, metric=metric, imported=imported,
                       contest=next((c['contest'] for c in contests if metric == f"contest:{c['resource_id']}"), None),
                       status='NOT_VERIFIED' if enabled else 'NOT_APPLICABLE', source_url=SOS,
                       explanation='No mapped official reference' if enabled else 'Reconciliation not requested')
            continue
        official = int(ref['official'])
        difference = abs(imported-official) if imported is not None else None
        yield dict(**ref, imported=imported, difference=difference,
                   percent_difference=round(100*difference/official, 6) if official and difference is not None else None,
                   status='NOT_VERIFIED' if difference is None else 'WARN' if difference else 'PASS',
                   explanation='Review source definitions and allocation before attributing any difference.')


def audit(root, out, elections, *, strict=False, include_reconciliation=False, compare_raw=False):
    database = root/'processed'/'elections.duckdb'
    report = dict(schema_version=1, audited_at=datetime.now(timezone.utc).isoformat(),
                  database=dict(path=str(database), bytes=database.stat().st_size if database.exists() else None),
                  elections=[], failed_resources=[], checks=[], reconciliation=[], geography=[],
                  county_turnout=[], statewide_contests=[], sources=[TLC, SOS])
    checks = report['checks']

    def collect(election, name, operation, fallback):
        try:
            return operation()
        except (duckdb.Error, OSError, ValueError, KeyError) as exc:
            checks.append(finding(election, name, name.replace('_', ' '), 'NOT_VERIFIED', error=str(exc)))
            return fallback

    try:
        with duckdb.connect(str(database), read_only=True) as db:
            tables = {r['name'] for r in query(db, 'SHOW TABLES')}
            available = set()
            for table, field in [('turnout', 'package'), ('results', 'package'), ('import_manifest', 'election_id')]:
                if table in tables:
                    values = collect(None, f'{table}_elections',
                                     lambda: query(db, f'SELECT DISTINCT {field} AS election FROM {table}'), [])
                    available.update(r['election'] for r in values if r['election'])
                    if any(not r['election'] or not r['election'].strip() for r in values):
                        checks.append(finding(None, f'{table}_election_id', 'Missing election association', 'FAIL', 'critical'))
            if not available:
                checks.append(finding(None, 'empty', 'No published elections found', 'FAIL', 'critical'))
            for table in sorted({'results', 'turnout'} - tables):
                checks.append(finding(None, f'{table}_missing', f'Missing {table} table', 'FAIL', 'critical'))
            selected = sorted(set(elections) if elections else available)
            for election in selected:
                if election not in available:
                    checks.append(finding(election, 'absent', 'Election absent from database', 'FAIL', 'critical'))
                    continue
                summary = dict(election=election)
                report['elections'].append(summary)
                manifest = collect(election, 'manifest', lambda: query(db,
                    'SELECT resource_id,resource_name,source_url,status,error_message,row_count,checksum '
                    'FROM import_manifest WHERE election_id=? ORDER BY resource_id', election), None)
                if manifest is not None:
                    status = Counter(row['status'] for row in manifest)
                    summary.update(published=len(manifest), **{s: status[s] for s in ('imported','failed','skipped','unsupported')})
                    for row in manifest:
                        if row['status'] == 'imported':
                            continue
                        name = row['resource_name'] or ''
                        impact = ('statewide' if STATEWIDE.search(name) or name.lower() == 'voter data'
                                  else 'local' if LOCAL.search(name) else 'unknown')
                        report['failed_resources'].append(dict(election=election, **row, contest=name,
                            jurisdiction=('Texas' if impact == 'statewide' else
                                          match.group(1) if (match := re.match(r'(.+? County)\b', name, re.I)) else None),
                            impact=impact,
                            critical_to_statewide={'statewide': True, 'local': False}.get(impact),
                            remediation='Retry the resource or locate its corresponding official returns.'))
                        checks.append(finding(election, f"coverage.{row['resource_id']}", f'Missing resource: {name}',
                                              'FAIL' if impact == 'statewide' else 'WARN',
                                              'critical' if impact == 'statewide' else 'warning', count=1))
                def cache_counts():
                    cache = json.loads((root/'raw'/election/'manifest.json').read_text())
                    return dict(downloaded=len(cache['resources']), download_failed=len(cache['failures']))
                summary.update(collect(election, 'download_manifest', cache_counts, {}))
                if manifest is not None:
                    actual = collect(election, 'manifest_row_counts', lambda: query(db, '''
                        SELECT resource_id, count(*) AS n FROM (
                            SELECT resource_id FROM turnout WHERE package=?
                            UNION ALL SELECT resource_id FROM results WHERE package=?
                        ) GROUP BY resource_id
                    ''', election, election), None)
                    if actual is not None:
                        actual_counts = {r['resource_id']: r['n'] for r in actual}
                        mismatches = [r['resource_id'] for r in manifest
                                      if r['row_count'] != actual_counts.get(r['resource_id'], 0)]
                        checks.append(finding(election, 'manifest_row_counts', 'Published row counts disagree with manifest',
                                              'FAIL' if mismatches else 'PASS', 'critical',
                                              count=len(mismatches), examples=mismatches[:3]))
                turnout = collect(election, 'turnout_summary', lambda: query(db, '''
                    SELECT count(*) AS turnout_rows,sum(registered) AS registered,sum(ballots) AS ballots,
                           round(100.0*sum(ballots)/nullif(sum(registered),0),6) AS turnout_pct,
                           count(DISTINCT left(cntyvtd,3)) AS turnout_counties,
                           list(DISTINCT vintage ORDER BY vintage) AS vintages,
                           count(registered) AS registration_values,count(ballots) AS turnout_values
                    FROM turnout WHERE package=?
                ''', election)[0], {})
                summary.update(turnout)
                if turnout and (not turnout['registration_values'] or not turnout['turnout_values']):
                    checks.append(finding(election, 'turnout_unavailable', 'Registration or turnout unavailable', 'FAIL', 'critical'))
                results = collect(election, 'result_summary', lambda: query(db, '''
                    SELECT count(*) AS result_rows,count(DISTINCT resource_id) AS contests,
                           count(DISTINCT (resource_id,source_column)) AS options
                    FROM results WHERE package=?
                ''', election)[0], {})
                summary.update(results)
                summary.update(collect(election, 'candidate_metadata_summary', lambda: query(db, '''
                    SELECT count(*) FILTER (WHERE candidate_code='W') AS write_in_rows,
                           count(*) FILTER (WHERE candidate_code IS NULL) AS unclassified_candidate_rows
                    FROM results WHERE package=?
                ''', election)[0], {}))
                if turnout and results:
                    summary['records'] = turnout['turnout_rows'] + results['result_rows']
                summary.update(collect(election, 'geography_summary', lambda: query(db, '''
                    SELECT count(DISTINCT left(cntyvtd,3)) AS counties,
                           count(DISTINCT (vintage,vtdkey)) AS vtds
                    FROM (SELECT vintage,vtdkey,cntyvtd FROM turnout WHERE package=?
                          UNION ALL SELECT vintage,vtdkey,cntyvtd FROM results WHERE package=?)
                ''', election, election)[0], {}))
                if election.endswith('_general') and 'turnout_counties' in turnout:
                    missing_counties = collect(election, 'county_coverage_query', lambda: query(db, '''
                        SELECT lpad(n::VARCHAR,3,'0') AS county FROM range(1,508,2) AS f(n)
                        EXCEPT SELECT left(cntyvtd,3) FROM turnout WHERE package=? ORDER BY county
                    ''', election), None)
                    if missing_counties is not None:
                        checks.append(finding(election, 'county_coverage', 'Expected county codes absent from turnout',
                                              'FAIL' if missing_counties else 'PASS', 'critical',
                                              count=len(missing_counties), expected=0, examples=missing_counties[:10]))
                report['county_turnout'].extend(collect(election, 'county_turnout', lambda: query(db, '''
                    SELECT package AS election,vintage,left(cntyvtd,3) AS county,
                           sum(registered) AS registered,sum(ballots) AS ballots,
                           round(100.0*sum(ballots)/nullif(sum(registered),0),6) AS turnout_pct
                    FROM turnout WHERE package=? GROUP BY ALL ORDER BY ALL
                ''', election), []))
                contests = collect(election, 'statewide_contests', lambda: query(db, '''
                    SELECT package AS election, resource_id, contest, sum(votes) AS votes,
                           count(*) FILTER (WHERE votes IS NULL) AS null_votes
                    FROM results WHERE package=? GROUP BY ALL ORDER BY contest,resource_id
                ''', election), [])
                contests = [c for c in contests if STATEWIDE.search(c['contest'] or '')]
                for contest in contests:
                    ballots, votes = summary.get('ballots'), contest['votes']
                    contest['ballots_minus_votes'] = ballots-votes if ballots is not None and votes is not None else None
                report['statewide_contests'].extend(contests)
                checks.extend(findings(db, election, tables))
                report['reconciliation'].extend(collect(election, 'official_reconciliation',
                    lambda: list(reconcile(db, out, summary, contests, include_reconciliation)), []))
            for earlier, later in pairwise(e for e in selected if e in available):
                comparison = collect(later, 'geography_comparison', lambda: compare(db, earlier, later), None)
                if comparison:
                    report['geography'].append(comparison)
            if compare_raw:
                from .source_audit import compare_sources
                collect(None, 'raw_comparison', lambda: compare_sources(
                    db, root, [e for e in selected if e in available], report), None)
    except (duckdb.Error, OSError) as exc:
        checks.append(finding(None, 'database_unavailable', 'Database unavailable', 'FAIL', 'critical', error=str(exc)))

    write_reports(out, report)
    print(f'Audited {len(report["elections"])} elections. Reports: {out}')
    return int(any(c['status'] == 'FAIL' and c['severity'] == 'critical'
                   and (strict or c['check'] in {'database_unavailable','empty','absent'}) for c in checks))
