"""Reviewed metadata keyed by original election and resource identifiers."""

SOS = 'https://www.sos.texas.gov/elections/research-election-data/voter-registration-and-turnout-figures'
SENATE = 'https://www.senate.gov/states/TX/senators.htm'
PRES_2020 = 'https://txsos-prod.sos.texas.gov/elections/research-election-data/presidential-election-results'
PRES_2024 = 'https://www.archives.gov/files/electoral-college/2024/ascertainment-texas.pdf#page=2'
BALLOT_2024 = 'https://txsos-prod.sos.texas.gov/sites/default/files/form-library/documents/2024-ballot-certification.pdf#page=90'
CANVASS_2018 = 'https://elections.sos.state.tx.us/elchist331_state.htm'
CANVASS_2022 = 'https://journals.house.texas.gov/HJRNL/88R/HTML/88RDAY03FINAL.HTM'
ELECTIONS = [
    ('2018_general', '2018-11-06', 'midterm', CANVASS_2018),
    ('2020_general', '2020-11-03', 'presidential', SOS),
    ('2022_general', '2022-11-08', 'midterm', CANVASS_2022),
    ('2024_general', '2024-11-05', 'presidential', PRES_2024),
]
# Use exact resource IDs. Party mappings below are explicit, never suffix-derived.
CONTESTS = [
    ('2018_general','f99458f6-e0a4-465d-83a7-96188163c680','us_senate','tx-class-1',CANVASS_2018),
    ('2024_general','de57af43-70b6-4d1a-9141-8aa03ad7daf1','us_senate','tx-class-1',SENATE),
    ('2020_general','b7fe3d1b-fbb1-40c8-b4d2-b86462e0a740','president','tx-presidential',PRES_2020),
    ('2024_general','64baf1b2-8935-481e-b979-96f7b232128c','president','tx-presidential',PRES_2024),
    ('2018_general','a1151b58-c27f-4bd4-8862-6b296991fa07','governor','tx-governor',CANVASS_2018),
    ('2022_general','8af16027-7a9c-482f-a19b-ba0710f4c43b','governor','tx-governor',CANVASS_2022),
    ('2018_general','5e6ece88-4edf-42ac-9016-3cfcb6526b74','lieutenant_governor','tx-lt-governor',CANVASS_2018),
    ('2022_general','943abe42-a484-4c0d-9eb5-20db707e2574','lieutenant_governor','tx-lt-governor',CANVASS_2022),
    ('2018_general','c35cfcdd-f6b1-4e2f-8270-4484ac00a11c','attorney_general','tx-attorney-general',CANVASS_2018),
]
# Candidate columns are verified against the contest-specific official source.
CANDIDATES = {
    0: [('CruzR_18G_U.S. Sen','Ted Cruz','R'), ("O'RourkeD_18G_U.S. Sen","Beto O'Rourke",'D'),
        ('DikemanL_18G_U.S. Sen','Neal M. Dikeman','L')],
    1: [('CruzR_24G_U.S. Sen','Ted Cruz','R'), ('AllredD_24G_U.S. Sen','Colin Allred','D'),
        ('BrownL_24G_U.S. Sen','Ted Brown','L')],
    2: [('TrumpR_20G_President','Donald J. Trump','R'), ('BidenD_20G_President','Joseph R. Biden','D'),
        ('JorgensenL_20G_President','Jo Jorgensen','L'), ('HawkinsG_20G_President','Howie Hawkins','G')],
    3: [('TrumpR_24G_President','Donald J. Trump','R'), ('HarrisD_24G_President','Kamala D. Harris','D'),
        ('OliverL_24G_President','Chase Oliver','L'), ('SteinG_24G_President','Jill Stein','G')],
    4: [('AbbottR_18G_Governor','Greg Abbott','R'), ('ValdezD_18G_Governor','Lupe Valdez','D'),
        ('TippettsL_18G_Governor','Mark Jay Tippetts','L')],
    5: [('AbbottR_22G_Governor','Greg Abbott','R'), ("O'RourkeD_22G_Governor","Beto O'Rourke",'D'),
        ('TippettsL_22G_Governor','Mark Jay Tippetts','L'), ('BarriosG_22G_Governor','Delilah Barrios','G')],
    6: [('PatrickR_18G_Lt. Governor','Dan Patrick','R'), ('CollierD_18G_Lt. Governor','Mike Collier','D'),
        ('McKennonL_18G_Lt. Governor','Kerry Douglas McKennon','L')],
    7: [('PatrickR_22G_Lt. Governor','Dan Patrick','R'), ('CollierD_22G_Lt. Governor','Mike Collier','D'),
        ('SteeleL_22G_Lt. Governor','Shanna Steele','L')],
    8: [('PaxtonR_18G_Attorney Gen','Ken Paxton','R'), ('NelsonD_18G_Attorney Gen','Justin Nelson','D'),
        ('HarrisL_18G_Attorney Gen','Michael Ray Harris','L')],
}
PARTIES = [('D','Democratic'),('R','Republican'),('L','Libertarian'),('G','Green')]


def load_metadata(db):
    definitions = [
        ('election_metadata', 'election_id VARCHAR PRIMARY KEY, election_date DATE, election_cycle VARCHAR, source_url VARCHAR', ELECTIONS),
        ('contest_metadata', 'election_id VARCHAR, resource_id VARCHAR, office_id VARCHAR, comparison_group VARCHAR, source_url VARCHAR, PRIMARY KEY(election_id,resource_id)', CONTESTS),
        ('candidate_metadata', 'election_id VARCHAR, resource_id VARCHAR, source_column VARCHAR, full_name VARCHAR, party_id VARCHAR, source_url VARCHAR, PRIMARY KEY(election_id,resource_id,source_column)',
         [(CONTESTS[index][0], CONTESTS[index][1], column, name, party, BALLOT_2024 if index==1 else CONTESTS[index][4])
          for index, options in CANDIDATES.items() for column, name, party in options]),
        ('dim_party', 'party_id VARCHAR PRIMARY KEY, party_name VARCHAR', PARTIES),
    ]
    for table, schema, rows in definitions:
        db.execute(f'CREATE TABLE analytics.analytics.{table} ({schema})')
        if rows:
            db.executemany(f"INSERT INTO analytics.analytics.{table} VALUES ({','.join('?' for _ in rows[0])})", rows)
