"""Discover, cache, and normalize TLC election resources."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PORTAL = 'https://data.capitol.texas.gov'
DEFAULTS = ['2022_general', '2024_general']

def session():
    s = requests.Session()
    s.headers['User-Agent'] = 'texas-election-data/0.1 (research)'
    s.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[429,500,502,503,504], allowed_methods=['GET'])))
    return s

def discover(s, package):
    r = s.get(f'{PORTAL}/api/3/action/package_show', params={'id':package}, timeout=60)
    r.raise_for_status()
    obj = r.json()
    if not obj.get('success'): raise ValueError(obj)
    return obj['result']

def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2), encoding='utf-8')
    tmp.replace(path)

def download(root, package, refresh=False, delay=1.0, allow_incomplete=False):
    if not math.isfinite(delay) or delay < 0:
        raise ValueError('Delay must be a finite, non-negative number of seconds')
    s = session()
    meta = discover(s, package)
    folder = root/'raw'/package
    folder.mkdir(parents=True, exist_ok=True)
    write_json(folder/'package.json', meta)
    manifest = []
    failures = []
    for resource in meta['resources']:
        rid, url = resource['id'], resource['url']
        if not re.fullmatch(r'[A-Za-z0-9_-]+', rid): raise ValueError('Unsafe resource ID')
        path = folder/f'{rid}.raw'
        try:
            if not path.exists() or refresh:
                if delay:
                    time.sleep(delay)
                with s.get(url, timeout=(15,120), stream=True, headers={'Accept':'text/csv, application/json;q=0.9, */*;q=0.1'}) as response:
                    response.raise_for_status()
                    if 'text/html' in response.headers.get('Content-Type','').lower(): raise ValueError('HTML response instead of data')
                    tmp = path.with_suffix('.part')
                    with tmp.open('wb') as f:
                        for chunk in response.iter_content(1024*1024): f.write(chunk)
                    if not tmp.stat().st_size: raise ValueError('Empty response')
                    tmp.replace(path)
                print(f'Downloaded: [{package}]', resource['name'])
            else: print(f'Cached: [{package}]', resource['name'])
            manifest.append({'id':rid,'name':resource['name'],'url':url,'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'bytes':path.stat().st_size})
        except Exception as exc:
            failures.append({'id':rid,'name':resource['name'],'error':str(exc)})
            print(f'FAILED: [{package}]', resource['name'],exc)
    write_json(folder/'manifest.json', {'package':package,'checked_at':datetime.now(timezone.utc).isoformat(),'resources':manifest,'failures':failures})
    if failures:
        if not allow_incomplete:
            raise RuntimeError(f'{len(failures)} downloads failed; rerun to retry')
        print(f'WARNING: [{package}] {len(failures)} downloads failed; continuing with incomplete data')

def read_rows(path):
    text = path.read_bytes().decode('utf-8-sig')
    if text.lstrip().startswith(('[','{')):
        obj = json.loads(text)
        # Support flat arrays and common wrapper objects; fail on unknown shapes.
        for _ in range(4):
            if isinstance(obj,list): break
            if isinstance(obj,dict):
                key = next((k for k in ('data','results','records','value','result','rows') if k in obj),None)
                if key: obj = obj[key]; continue
            raise ValueError('Unsupported JSON shape')
        if not isinstance(obj,list) or not all(isinstance(r,dict) for r in obj): raise ValueError('Expected array of objects')
        rows = obj
    else:
        reader = csv.DictReader(io.StringIO(text), delimiter=',')
        rows = list(reader)
    if not rows: raise ValueError('No rows')
    return [{str(k).strip():v for k,v in row.items()} for row in rows]

def integer(value):
    if value is None or str(value).strip()=='': return None
    n = int(str(value).replace(',',''))
    if n < 0: raise ValueError('Negative count')
    return n

def normalize(rows, package, resource, vintage):
    turnout, votes = [], []
    for row in rows:
        keys = {k.casefold():k for k in row}
        def get(name): return row.get(keys.get(name.casefold(),''))
        raw = str(get('CNTYVTD') or '').strip()
        # CNTYVTD is text: county prefix + VTD name, including letters, '-' and '/'.
        # Preserve these characters; removing them could collapse distinct geography.
        if not re.fullmatch(r'(?:[0-9]{1,7}|[0-9]{3}[A-Za-z0-9/-]{4,5})', raw):
            raise ValueError(f'Invalid CNTYVTD: {raw!r}')
        vtd = raw.zfill(7)
        key = integer(get('VTDKEY'))
        if key is None: raise ValueError('Missing VTDKEY')
        base = (package,vintage,vtd,key,resource['id'])
        if 'voter_registration' in keys and 'turnout' in keys:
            ss = get('Spanish_Surname_Turnout')
            turnout.append((*base,integer(get('Voter_Registration')),integer(get('Turnout')),integer(get('Spanish_Surname_Voter_Registration')),None if ss in (None,'') else float(ss)))
        else:
            cols = [k for k in row if k.casefold() not in ('cntyvtd','vtdkey')]
            if not cols: raise ValueError('No candidate columns')
            for col in cols:
                m = re.fullmatch(r'(.+?)_([0-9]{2}[A-Za-z0-9]+)_(.+)',col)
                if not m: raise ValueError(f'Unrecognized result column {col!r}')
                candidate, election, office = m.groups()
                # Candidate/party labels are provisional; preserve original tokens.
                code = candidate[-1] if candidate[-1] in 'DRLWG' else None
                label = candidate[:-1] if code else candidate
                votes.append((*base,resource['name'],col,election,office,label,code,integer(row[col])))
    return turnout,votes

SCHEMA = '''
CREATE TABLE turnout (package VARCHAR, vintage VARCHAR, cntyvtd VARCHAR, vtdkey BIGINT, resource_id VARCHAR, registered BIGINT, ballots BIGINT, ss_registered BIGINT, ss_turnout_raw DOUBLE, PRIMARY KEY(package,vintage,vtdkey));
CREATE TABLE results (package VARCHAR, vintage VARCHAR, cntyvtd VARCHAR, vtdkey BIGINT, resource_id VARCHAR, contest VARCHAR, source_column VARCHAR, election_code VARCHAR, office_raw VARCHAR, candidate_label VARCHAR, candidate_code VARCHAR, votes BIGINT, PRIMARY KEY(package,vintage,vtdkey,resource_id,source_column));
CREATE VIEW turnout_metrics AS SELECT *, ballots::DOUBLE / nullif(registered,0) AS turnout_rate, registered-ballots AS did_not_vote FROM turnout;
CREATE VIEW contest_metrics AS SELECT *, sum(votes) OVER (PARTITION BY package,vintage,vtdkey,resource_id) AS contest_votes, votes::DOUBLE / nullif(sum(votes) OVER (PARTITION BY package,vintage,vtdkey,resource_id),0) AS vote_share FROM results;
CREATE VIEW county_turnout AS SELECT package,vintage,left(cntyvtd,3) AS county_code,sum(registered) AS registered,sum(ballots) AS ballots,sum(ballots)::DOUBLE/nullif(sum(registered),0) AS turnout_rate FROM turnout GROUP BY ALL;
'''

def build(root, packages, vintage, allow_incomplete=False):
    import duckdb
    out = root/'processed'; out.mkdir(parents=True,exist_ok=True)
    temp = out/'build.duckdb'; temp.unlink(missing_ok=True)
    db = duckdb.connect(str(temp))
    issues=[]
    missing=[]
    try:
        db.execute(SCHEMA)
        db.execute('''CREATE TABLE import_manifest (
            election_id VARCHAR, resource_id VARCHAR, resource_name VARCHAR,
            source_url VARCHAR, status VARCHAR, error_message VARCHAR,
            row_count BIGINT, checksum VARCHAR, imported_at TIMESTAMPTZ,
            attempt_count BIGINT, resource_type VARCHAR, failure_stage VARCHAR,
            PRIMARY KEY (election_id, resource_id)
        )''')
        imported_at = datetime.now(timezone.utc)
        db.execute('CREATE TABLE build_issues (package VARCHAR, resource_id VARCHAR, resource VARCHAR, stage VARCHAR, error VARCHAR)')
        for package in packages:
            folder=root/'raw'/package
            manifest=json.loads((folder/'manifest.json').read_text())
            if manifest['failures'] and not allow_incomplete:
                raise ValueError(f'Incomplete downloads: {package}; use --allow-incomplete to build available resources')
            package_path = folder/'package.json'
            metadata = json.loads(package_path.read_text()) if package_path.exists() else {}
            urls = {resource['id']: resource.get('url') for resource in metadata.get('resources', [])}
            for failure in manifest['failures']:
                db.execute('INSERT INTO import_manifest VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', [
                    package, failure['id'], failure['name'], urls.get(failure['id']),
                    'failed', failure['error'], 0, None, None, None, None, 'download',
                ])
                issue = {'package':package,'resource_id':failure['id'],'resource':failure['name'],'stage':'download','error':failure['error']}
                missing.append(issue)
                db.execute('INSERT INTO build_issues VALUES (?,?,?,?,?)', list(issue.values()))
                print(f'WARNING: Missing download: [{package}]', failure['name'])
            for resource in manifest['resources']:
                try:
                    path=folder/resource['file']
                    if hashlib.sha256(path.read_bytes()).hexdigest()!=resource['sha256']: raise ValueError('Checksum mismatch')
                    t,v=normalize(read_rows(path),package,resource,vintage)
                    if t: db.executemany('INSERT INTO turnout VALUES (?,?,?,?,?,?,?,?,?)',t)
                    if v: db.executemany('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',v)
                    db.execute('INSERT INTO import_manifest VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', [
                        package, resource['id'], resource['name'], resource.get('url') or urls.get(resource['id']),
                        'imported', None, len(t)+len(v), resource['sha256'], imported_at,
                        None, 'turnout' if t else 'results', None,
                    ])
                    print(f'Imported: [{package}]', resource['name'], len(t)+len(v))
                except Exception as exc:
                    issues.append({'package':package,'resource':resource['name'],'error':str(exc)})
                    print(f'FAILED: [{package}]', resource['name'], exc)
        write_json(out/'build_issues.json',missing + issues)
        if issues: raise RuntimeError('Build incomplete; see build_issues.json. Existing database preserved.')
        for table in ('turnout','results'):
            print(table,db.execute(f'SELECT count(*) FROM {table}').fetchone()[0])
            db.execute(f'COPY {table} TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[str(out/f'{table}.parquet')])
    finally: db.close()
    temp.replace(out/'elections.duckdb')
    if missing:
        print(f'WARNING: Built incomplete dataset; {len(missing)} missing resources. See build_issues.json or query build_issues in DuckDB.')

def status(root, packages):
    import duckdb

    cache = {path.parent.name: path for path in (root/'raw').glob('*/manifest.json')}
    processed = root/'processed'
    database = processed/'elections.duckdb'
    published = {}
    legacy = set()
    if database.exists():
        with duckdb.connect(str(database), read_only=True) as db:
            tables = {name for (name,) in db.execute('SHOW TABLES').fetchall()}
            if 'import_manifest' in tables:
                for election, name, state, error in db.execute(
                    'SELECT election_id, resource_name, status, error_message FROM import_manifest ORDER BY resource_name'
                ).fetchall():
                    published.setdefault(election, []).append((name, state, error))
            else:
                legacy.update(election for (election,) in db.execute(
                    'SELECT package FROM turnout UNION SELECT package FROM results'
                ).fetchall())

    report = processed/'build_issues.json'
    issues = json.loads(report.read_text()) if report.exists() else []
    for package in packages or sorted(cache.keys() | published.keys() | legacy):
        print(package)
        if package in cache:
            manifest = json.loads(cache[package].read_text())
            print(f"  Cache: {len(manifest['resources'])} available, {len(manifest['failures'])} failed")
            if packages:
                for failure in manifest['failures']:
                    print(f"    {failure['name']}: {failure['error']}")
        else:
            print('  Cache: no download manifest')
        if package in published:
            rows = published[package]
            imported = sum(state == 'imported' for _, state, _ in rows)
            print(f'  Published: {imported}/{len(rows)} resources imported')
            if packages:
                for name, state, error in rows:
                    if state != 'imported':
                        print(f'    {name}: {state} ({error})')
        elif package in legacy:
            print('  Published: legacy build, resource coverage unknown')
        else:
            print('  Published: absent')
        for issue in issues:
            if issue['package'] == package and issue.get('stage') != 'download':
                print(f"  Build issue: {issue['resource']}: {issue['error']}")


def delay_seconds(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds < 0:
        raise argparse.ArgumentTypeError('delay must be a finite, non-negative number of seconds')
    return seconds

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',type=Path,default=Path('data'))
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('discover','download','build','sync'):
        cmd=sub.add_parser(name); cmd.add_argument('packages',nargs='*',default=DEFAULTS)
        if name in ('download','sync'):
            cmd.add_argument('--refresh',action='store_true')
            cmd.add_argument('--delay',type=delay_seconds,default=1.0,metavar='SECONDS',help='pause before each resource download (default: 1 second; 0 disables)')
        if name in ('build','sync'):
            cmd.add_argument('--vintage',default='2024-general')
            cmd.add_argument('--allow-incomplete',action='store_true',help='build available resources despite failed downloads; record missing resources')
    status_cmd = sub.add_parser('status', help='show cached and published election coverage')
    status_cmd.add_argument('packages', nargs='*')
    audit_cmd = sub.add_parser('audit', help='audit the published election database')
    audit_cmd.add_argument('packages', nargs='*')
    audit_cmd.add_argument('--output', type=Path, default=Path('reports/audit'))
    audit_cmd.add_argument('--reconcile', action='store_true')
    audit_cmd.add_argument('--compare-raw', action='store_true')
    audit_cmd.add_argument('--strict', action='store_true')
    boundaries = sub.add_parser('verify-boundaries', help='check 2024 TLC boundary identifiers')
    boundaries.add_argument('--archive', type=Path)
    boundaries.add_argument('--output', type=Path, default=Path('reports/geography/vtd-2024.json'))
    geo = sub.add_parser('geo', help='download, build, and audit 2024 geography')
    geo.add_argument('action', choices=['download', 'build', 'validate', 'sync'])
    geo.add_argument('--strict', action='store_true', help='fail on spatial warnings')
    demographics = sub.add_parser('demographics', help='acquire and validate 2020 Census population')
    demographics.add_argument('action', choices=['discover', 'download', 'build', 'validate', 'sync', 'status'])
    demographics.add_argument('--output', type=Path, default=Path('reports/demographics'))
    demographics.add_argument('--refresh', action='store_true')
    demographics.add_argument('--delay', type=delay_seconds, default=1.0)
    demographics.add_argument('--strict', action='store_true')
    analytics = sub.add_parser('analytics', help='build, validate and export the unified analytical layer')
    analytics.add_argument('action', choices=['build','validate','export','status','sync','metrics','comparisons','benchmark'])
    analytics.add_argument('--reports', type=Path, default=Path('reports'))
    analytics.add_argument('--output', type=Path, default=Path('reports/analytics'))
    analytics.add_argument('--strict', action='store_true', help='also check audit and export fingerprints during validation')
    args=p.parse_args()
    if args.command == 'analytics':
        import duckdb
        from .analytics import run
        try:
            result = run(args.data_dir, args.action, args.reports, args.output, args.strict)
        except (OSError, ValueError, KeyError, duckdb.Error) as exc:
            analytics.exit(1, f'Analytics {args.action} failed: {exc}\n')
        raise SystemExit(result)
    if args.command == 'demographics':
        import duckdb
        from zipfile import BadZipFile
        from .demographics import run
        try:
            result = run(args.data_dir, args.action, args.output, args.refresh, args.delay, args.strict)
        except (OSError, ValueError, KeyError, duckdb.Error, requests.RequestException, BadZipFile) as exc:
            demographics.exit(1, f'Demographics {args.action} failed: {exc}\n')
        raise SystemExit(result)
    if args.command == 'geo':
        from .spatial import run_geo
        import duckdb
        try:
            result = run_geo(args.data_dir, args.action, args.strict)
        except (OSError, ValueError, duckdb.Error, requests.RequestException) as exc:
            geo.exit(1, f'Spatial {args.action} failed: {exc}\n')
        raise SystemExit(result)
    if args.command == 'verify-boundaries':
        from .geography import verify_boundaries
        archive = args.archive or args.data_dir/'geography'/'2024-general'/'vtds_24pg.zip'
        try:
            result = verify_boundaries(args.data_dir/'processed'/'elections.duckdb', archive, args.output)
        except (OSError, ValueError, KeyError) as exc:
            boundaries.exit(1, f'Boundary verification failed: {exc}\n')
        raise SystemExit(result)
    if args.command == 'audit':
        from .audit import audit
        raise SystemExit(audit(args.data_dir, args.output, args.packages, strict=args.strict,
                               include_reconciliation=args.reconcile, compare_raw=args.compare_raw))
    if args.command == 'status':
        status(args.data_dir, args.packages)
        return
    if args.command=='discover':
        for pkg in args.packages:
            meta=discover(session(),pkg)
            print(pkg,len(meta['resources']),'resources')
            for r in meta['resources']: print(f'[{pkg}]', r['name'], r['url'])
    if args.command in ('download','sync'):
        for pkg in args.packages:
            download(args.data_dir,pkg,args.refresh,delay=args.delay,allow_incomplete=args.command=='sync' and args.allow_incomplete)
    if args.command in ('build','sync'): build(args.data_dir,args.packages,args.vintage,allow_incomplete=args.allow_incomplete)

if __name__=='__main__': main()
