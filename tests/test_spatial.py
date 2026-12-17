import geopandas as gpd
from shapely.geometry import Point, Polygon, box

from txelections.spatial import ANALYTICAL_CRS, geometry_issues, topology


def test_geometry_validation_reports_missing_empty_and_malformed():
    frame = gpd.GeoDataFrame(
        {'vtdkey': [1, 2, 3, 4, 5]},
        geometry=[None, Polygon(), Point(1, 1),
                  Polygon([(0, 0), (10, 10), (0, 10), (10, 0)]), box(0, 0, 10, 10)],
        crs=ANALYTICAL_CRS,
    )
    issues = geometry_issues(frame, 'vtdkey')
    assert [issue['identifier'] for issue in issues] == ['1', '2', '3', '4']


def test_topology_distinguishes_overlap_gap_and_outside_county():
    county = gpd.GeoDataFrame({'county_fips': ['48001']},
                              geometry=[box(0, 0, 20, 20)], crs=ANALYTICAL_CRS)
    donut = Polygon(box(0, 0, 20, 20).exterior.coords,
                    [box(5, 5, 10, 10).exterior.coords])
    vtd = gpd.GeoDataFrame({'county_fips': ['48001', '48001'], 'vtdkey': [1, 2]},
                            geometry=[donut, box(18, 0, 22, 10)], crs=ANALYTICAL_CRS)
    report = topology(vtd, county)
    assert report['vtd_overlaps'] == [dict(first='1', second='2', square_meters=20)]
    assert report['vtd_outside_county'][0]['outside_square_meters'] == 20
    coverage = report['county_coverage'][0]
    assert coverage['internal_gap_count'] == 1
    assert coverage['uncovered_square_meters'] == 25


def test_polygon_repair_keeps_archival_geometry():
    from txelections.spatial import repair_invalid_polygons

    bowtie = Polygon([(0, 0), (10, 10), (0, 10), (10, 0)])
    frame = gpd.GeoDataFrame({'vtdkey': [1]}, geometry=[bowtie], crs=ANALYTICAL_CRS)
    repaired, changes = repair_invalid_polygons(frame, 'vtdkey')
    assert not frame.geometry.iloc[0].is_valid
    assert repaired.geometry.iloc[0].is_valid
    assert changes[0]['identifier'] == '1'
