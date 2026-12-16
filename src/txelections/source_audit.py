"""Compare raw TLC records with the published DuckDB tables."""

import hashlib
from collections import Counter
from decimal import Decimal
from pathlib import Path

from .audit import finding, query
from .cli import read_rows


def count(value):
    if value is None or not str(value).strip():
        return None
    number = Decimal(str(value).replace(',', ''))
    if number != number.to_integral_value():
        raise ValueError(f'Noninteger source value: {value!r}')
    return int(number)


def raw_records(path, kind):
    rows = Counter()
    for original in read_rows(path):
        fields = {name.casefold(): value for name, value in original.items()}
        geography = (str(fields['cntyvtd']).strip().zfill(7), count(fields['vtdkey']))
        if kind == 'turnout':
            ss = fields.get('spanish_surname_turnout')
            rows[(*geography, count(fields['voter_registration']), count(fields['turnout']),
                  count(fields.get('spanish_surname_voter_registration')),
                  None if ss is None or ss == '' else float(ss))] += 1
        else:
            for column, value in original.items():
                if column.casefold() not in {'cntyvtd', 'vtdkey'}:
                    rows[(*geography, column, count(value))] += 1
    return rows


def compare_sources(db, root, elections, report):
    report['source_comparison'] = []
    report['turnout_flags'] = []
    report['outlier_summary'] = []
    report['outlier_counties'] = []
    comparable = {}
    resource_names = {}
    for election in elections:
        resources = query(db, """
            SELECT resource_id,resource_name,resource_type,checksum FROM import_manifest
            WHERE election_id=? AND status='imported' ORDER BY resource_id
        """, election)
        for resource in resources:
            rid = resource['resource_id']
            kind = resource['resource_type']
            resource_names[election, rid] = resource['resource_name']
            item = dict(election=election, **resource)
            report['source_comparison'].append(item)
            try:
                if Path(rid).name != rid or rid in {'.', '..'}:
                    raise ValueError('Unsafe resource identifier')
                path = root/'raw'/election/f'{rid}.raw'
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != resource['checksum']:
                    item.update(status='NOT_VERIFIED', error='Cache checksum differs from published checksum',
                                cache_checksum=digest)
                    report['checks'].append(finding(election, f'raw.{rid}', item['error'],
                                                    'NOT_VERIFIED', 'warning'))
                    continue
                if kind not in {'turnout', 'results'}:
                    raise ValueError(f'Unsupported resource type: {kind!r}')
                raw = raw_records(path, kind)
                fields = ('cntyvtd,vtdkey,registered,ballots,ss_registered,ss_turnout_raw'
                          if kind == 'turnout' else 'cntyvtd,vtdkey,source_column,votes')
                table = 'turnout' if kind == 'turnout' else 'results'
                published = Counter(db.execute(f'SELECT {fields} FROM {table} WHERE package=? AND resource_id=?',
                                               [election, rid]).fetchall())
                missing, extra = raw-published, published-raw
                match = not (missing or extra)
                item.update(status='PASS' if match else 'FAIL', raw_rows=raw.total(),
                            published_rows=published.total(), raw_only=missing.total(),
                            published_only=extra.total(),
                            examples_raw_only=sorted(missing, key=repr)[:3],
                            examples_published_only=sorted(extra, key=repr)[:3])
                comparable[election, rid] = match
                if not match:
                    report['checks'].append(finding(election, f'raw.{rid}', 'Raw and published rows differ',
                                                    'FAIL', 'critical', count=missing.total()+extra.total()))
            except (OSError, ValueError, ArithmeticError, KeyError) as exc:
                item.update(status='NOT_VERIFIED', error=str(exc))
                report['checks'].append(finding(election, f'raw.{rid}', 'Raw comparison could not be verified',
                                                'NOT_VERIFIED', 'warning', error=str(exc)))

    for election in elections:
        turnout_ids = [r['resource_id'] for r in report['source_comparison']
                       if r['election'] == election and r['resource_type'] == 'turnout']
        turnout_matches = bool(turnout_ids) and all(comparable.get((election, rid)) for rid in turnout_ids)
        flags = query(db, """
            SELECT package AS election, vintage, vtdkey, cntyvtd, left(cntyvtd,3) AS county,
                   resource_id, 'ballots_over_registration' AS flag, ballots AS observed,
                   registered AS comparison, ballots-registered AS excess
            FROM turnout WHERE package=? AND ballots>registered
            UNION ALL
            SELECT r.package, r.vintage, r.vtdkey, r.cntyvtd, left(r.cntyvtd,3), r.resource_id,
                   'contest_over_ballots', sum(r.votes), max(t.ballots), sum(r.votes)-max(t.ballots)
            FROM results r JOIN turnout t USING (package,vintage,vtdkey,cntyvtd)
            WHERE r.package=? GROUP BY r.package,r.vintage,r.vtdkey,r.cntyvtd,r.resource_id
            HAVING sum(r.votes)>max(t.ballots)
            ORDER BY flag,excess DESC,vtdkey,resource_id
        """, election, election)
        for flag in flags:
            flag['resource_name'] = resource_names.get((election, flag['resource_id']))
            flag['raw_confirmed'] = turnout_matches and bool(comparable.get((election, flag['resource_id'])))
        report['turnout_flags'].extend(flags)

    recurring = {}
    for flag in report['turnout_flags']:
        key = (flag['flag'], flag['vintage'], flag['vtdkey'], flag['cntyvtd'])
        recurring.setdefault(key, set()).add(flag['election'])
    groups = {}
    counties = {}
    for flag in report['turnout_flags']:
        key = (flag['flag'], flag['vintage'], flag['vtdkey'], flag['cntyvtd'])
        flag['elections_affected'] = len(recurring[key])
        groups.setdefault((flag['election'], flag['flag']), []).append(flag)
        counties.setdefault((flag['election'], flag['flag'], flag['county']), []).append(flag)
    for (election, flag), rows in sorted(groups.items()):
        report['outlier_summary'].append(dict(
            election=election, flag=flag, records=len(rows), excess=sum(r['excess'] for r in rows),
            maximum=max(r['excess'] for r in rows), one_to_three=sum(r['excess'] <= 3 for r in rows),
            raw_confirmed=sum(r['raw_confirmed'] for r in rows),
            recurring_vtds=len({r['vtdkey'] for r in rows if r['elections_affected'] > 1}),
        ))
    for (election, flag, county), rows in sorted(counties.items()):
        report['outlier_counties'].append(dict(election=election, flag=flag, county=county,
                                               records=len(rows), excess=sum(r['excess'] for r in rows)))
    # A verified record-level match gives the same aggregate for each mapped metric.
    for row in report['reconciliation']:
        election, metric = row['election'], row['metric']
        if metric.startswith(('contest:', 'candidate:')):
            ids = [metric.partition(':')[2].split('|', 1)[0]]
        else:
            ids = [r['resource_id'] for r in report['source_comparison']
                   if r['election'] == election and r['resource_type'] == 'turnout']
        verified = bool(ids) and all(comparable.get((election, rid)) for rid in ids)
        row['raw_tlc'] = row['imported'] if verified else None
        row['raw_match_verified'] = verified
