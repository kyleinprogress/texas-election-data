import json
import sys
from pathlib import Path

import duckdb
import pytest

from txelections import analytics, cli
from txelections.analytical_metadata import CONTESTS


@pytest.fixture
def source_layers(tmp_path):
    processed = tmp_path/'processed'
    (processed/'geography').mkdir(parents=True)
    (processed/'demographics').mkdir()
    elections = processed/'elections.duckdb'
    with duckdb.connect(str(elections)) as db:
        db.execute(cli.SCHEMA)
        db.execute('''CREATE TABLE import_manifest (
            election_id VARCHAR, resource_id VARCHAR, resource_name VARCHAR,
            source_url VARCHAR, status VARCHAR, row_count BIGINT,error_message VARCHAR)''')
        turnout = [
            ('2018_general','v','0010001',1,'turnout',100,50,None,None),
            ('2018_general','v','0010002',2,'turnout',300,240,None,None),
            ('2018_general','v','0030001',3,'turnout',0,1,None,None),
            ('2022_general','v','0010001',1,'turnout',120,72,None,None),
            ('2022_general','v','0010002',2,'turnout',300,270,None,None),
            ('2022_general','v','0030001',3,'turnout',20,None,None,None),
        ]
        db.executemany('INSERT INTO turnout VALUES (?,?,?,?,?,?,?,?,?)',turnout)
        for index, choices in [
            (4,[('AbbottR_18G_Governor','Abbott','R',30),('ValdezD_18G_Governor','Valdez','D',20),
                ('ExampleW_18G_Governor','Example','W',1)]),
            (5,[('AbbottR_22G_Governor','Abbott','R',30),("O'RourkeD_22G_Governor","O'Rourke",'D',35)]),
        ]:
            election, resource, *_ = CONTESTS[index]
            for key, code in [(1,'0010001'),(2,'0010002'),(3,'0030001')]:
                db.executemany('INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',[
                    (election,'v',code,key,resource,'Governor',column,election[:4]+'G',
                     'Governor',label,party,votes) for column,label,party,votes in choices])
        db.execute("""INSERT INTO import_manifest
            SELECT package,resource_id,min(contest),NULL,'imported',count(*),NULL FROM results GROUP BY ALL
            UNION ALL SELECT package,resource_id,'Voter Data',NULL,'imported',count(*),NULL FROM turnout GROUP BY ALL
            UNION ALL SELECT '2022_general','missing','Local contest',NULL,'failed',0,'HTTP 500'""")
    with duckdb.connect(str(processed/'geography'/'spatial.duckdb')) as db:
        db.execute("""CREATE SCHEMA geography;
        CREATE TABLE geography.vtd AS SELECT * FROM (VALUES
            ('v',1,'48001','0001','0010001'),('v',2,'48001','0002','0010002'),('v',3,'48003','0001','0030001')
        ) t(geography_vintage,vtdkey,county_fips,vtd,cntyvtd);
        CREATE TABLE geography.county AS SELECT * FROM (VALUES ('v','48001','A'),('v','48003','B'))
        t(geography_vintage,county_fips,name);
        CREATE TABLE geography.provenance AS SELECT 'v' AS vintage""")
    with duckdb.connect(str(processed/'demographics'/'demographics.duckdb')) as db:
        db.execute("""CREATE SCHEMA demographics;
        CREATE TABLE demographics.demographics.vtd_population_summary AS SELECT * FROM (VALUES
            ('v',1,'48001',2020,'published_count',200,150),('v',2,'48001',2020,'published_count',500,300),
            ('v',3,'48003',2020,'published_count',0,0)
        ) t(geography_vintage,vtdkey,county_fips,observation_year,measurement_type,population,voting_age_population);
        CREATE TABLE demographics.demographics.datasets AS
          SELECT 'tlc-2020-vtd' AS dataset,'2020-04-01' AS observed_on;
        CREATE TABLE demographics.demographics.observations AS
          SELECT 'tlc-2020-vtd' AS dataset,'vtd' AS geographic_type,vtdkey::VARCHAR AS geographic_id,
                 geography_vintage,vtdkey,county_fips,'total' AS variable,'Population' AS universe,
                 population AS value,'2020-04-01' AS observed_on,'fixture' AS sha256
          FROM demographics.demographics.vtd_population_summary;
        CREATE TABLE demographics.demographics.variables AS SELECT 'total' AS variable;
        CREATE TABLE demographics.demographics.data_quality_flags AS
          SELECT 'WARN' AS status,'Label differs' AS description,1 AS vtdkey,'48001' AS county_fips,
                 'display' AS source_label,'0001' AS boundary_label""")
    return tmp_path


def test_analytics_verified_metrics_and_portable_snapshot(source_layers):
    root = source_layers
    before = {path:analytics.sha256(path) for path in (root/'processed').rglob('*.duckdb')}
    report = analytics.build(root,root/'unavailable-audit',root/'report',True)
    assert report['status']=='PASS'
    assert report['facts']['fact_turnout']==6
    assert len(report['contest_comparisons'])==1
    assert len(report['exports'])==len(analytics.EXPORTS)
    assert all(analytics.sha256(path)==digest for path,digest in before.items())
    db_path = root/'processed'/'analytics'/'analytics.duckdb'
    with duckdb.connect(str(db_path),read_only=True) as db:
        assert db.sql('''SELECT turnout_rate FROM analytics.analytics.county_election_summary
            WHERE election_id='2018_general' AND county_fips='48001' ''').fetchone()[0]==pytest.approx(290/400)
        assert db.sql('''SELECT turnout_rate,nonvoter_count FROM analytics.analytics.vtd_election_summary
            WHERE election_id='2018_general' AND vtdkey=3''').fetchone()==(None,-1)
        assert db.sql('''SELECT ballots_cast FROM analytics.analytics.statewide_election_summary
            WHERE election_id='2022_general' ''').fetchone()==(None,)
        components = db.sql('''SELECT registration_component,turnout_component,residual
            FROM analytics.analytics.participation_decomposition WHERE geography_level='county' AND geography_id='48001' ''').fetchone()
        assert sum(components[:2])==pytest.approx(52)
        assert components[2]==pytest.approx(0,abs=1e-6)
        assert db.sql('''SELECT party_id,write_in FROM analytics.analytics.dim_candidate WHERE source_column LIKE 'ExampleW%' ''').fetchone()==(None,True)
        share = db.sql('''SELECT party_vote_share,two_party_vote_share,two_party_margin_pp
            FROM analytics.analytics.party_results
            WHERE geography_level='state' AND election_id='2018_general' AND party_id='R' ''').fetchone()
        assert share==pytest.approx((30/51,.6,20))
        assert db.sql('''SELECT vote_share_change_pp FROM analytics.analytics.contest_change
             WHERE geography_level='state' AND party_id='R' ''').fetchone()[0]==pytest.approx(100*(30/65-30/51))
        assert db.sql('''SELECT demographic_status,ballots_per_2020_vap,demographic_observed_on
            FROM analytics.analytics.demographic_context WHERE vtdkey=3 ORDER BY election_id LIMIT 1''').fetchone()==(
                'zero_population',None,'2020-04-01')
        assert db.sql('''SELECT warning_count,demographic_warning_count FROM analytics.analytics.demographic_context
            WHERE election_id='2018_general' AND vtdkey=1''').fetchone()==(0,1)
        assert db.sql("SELECT count(*) FROM analytics.analytics.data_quality WHERE flag_type='missing_resource'").fetchone()==(1,)


def test_failed_build_preserves_previous_database(source_layers):
    root = source_layers
    analytics.build(root,root/'audit',root/'report',False)
    target = root/'processed'/'analytics'/'analytics.duckdb'
    before = analytics.sha256(target)
    with duckdb.connect(str(root/'processed'/'elections.duckdb')) as db:
        db.execute("UPDATE turnout SET vintage='unknown' WHERE package='2018_general'")
    with pytest.raises(ValueError,match='previous published outputs preserved'):
        analytics.build(root,root/'audit',root/'report',False)
    assert analytics.sha256(target)==before
    report = json.loads((root/'report'/'analytical-data-report.json').read_text())
    assert any(c['check']=='fact_turnout_geography' and c['status']=='FAIL' for c in report['checks'])


def test_missing_sources_exit(tmp_path,monkeypatch,capsys):
    monkeypatch.setattr(sys,'argv',['txelections','--data-dir',str(tmp_path),'analytics','build'])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code==1
    assert 'Missing published source' in capsys.readouterr().err


def test_strict_validation_detects_changed_export(source_layers):
    root = source_layers
    output = root/'reports'
    reports = root/'audit'
    analytics.build(root,reports,output,True)
    database = root/'processed'/'analytics'
    with (database/'exports'/'elections.parquet').open('ab') as stream:
        stream.write(b'corruption')
    assert analytics.run(root,'validate',reports,output,True)==1
    audit = json.loads((output/'analytical-data-report.json').read_text())
    assert any(row['check']=='export_fingerprint' and row['error']=='elections.parquet'
               for row in audit['checks'])
