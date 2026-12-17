"""Read a small sample of the map-ready turnout contract."""

import duckdb

with duckdb.connect('data/processed/analytics/analytics.duckdb', read_only=True) as connection:
    print(connection.execute("""
        SELECT geography_vintage,geography_id,election_id,metric_id,metric_value,unit,quality_status
        FROM analytics.analytics.map_turnout_metrics
        WHERE geography_level='vtd' AND election_id=? AND metric_id='turnout_rate'
        ORDER BY geography_id LIMIT 5
    """, ['2024_general']).fetchall())
