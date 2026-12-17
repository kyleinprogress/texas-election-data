import json
from zipfile import ZipFile

import duckdb
import shapefile

from txelections.geography import verify_boundaries


def test_verify_boundary_fips_and_mapping(tmp_path):
    stem = tmp_path/'boundary'
    with shapefile.Writer(str(stem), shapeType=shapefile.POINT) as writer:
        for name, kind in [('CNTYKEY', 'N'), ('VTD', 'C'), ('CNTYVTD', 'C'),
                           ('VTDKEY', 'N'), ('CNTY', 'N')]:
            writer.field(name, kind)
        writer.point(0, 0)
        writer.record(15, '4186A', '154186A', 1000, 29)
    archive = tmp_path/'boundary.zip'
    with ZipFile(archive, 'w') as zipped:
        for suffix in ('.shp', '.dbf'):
            file = stem.with_suffix(suffix)
            zipped.write(file, file.name)
    database = tmp_path/'elections.duckdb'
    output = tmp_path/'report.json'
    with duckdb.connect(str(database)) as db:
        db.execute("""CREATE TABLE turnout AS SELECT '2024_general' AS package,
                   '2024-general' AS vintage, 1000 AS vtdkey, '0294186A' AS cntyvtd""")
        db.execute('CREATE TABLE results AS SELECT * FROM turnout')
    assert verify_boundaries(database, archive, output) == 0

    with duckdb.connect(str(database)) as db:
        db.execute("UPDATE results SET cntyvtd='0294186B'")
    assert verify_boundaries(database, archive, output) == 1
    conflicts = json.loads(output.read_text())['datasets'][1]['conflicting_codes']
    assert conflicts == [dict(vtdkey=1000, election_code='0294186B', boundary_code='0294186A')]
