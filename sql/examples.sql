-- Run against data/processed/elections.duckdb.
SELECT * FROM county_turnout ORDER BY package, county_code;
SELECT contest, candidate_label, candidate_code, sum(votes) AS votes
FROM results WHERE package='2024_general' AND contest='U.S. Senator'
GROUP BY ALL ORDER BY votes DESC;
-- Compare turnout rates only on a verified common geography vintage.
SELECT a.cntyvtd, a.turnout_rate AS rate_2022, b.turnout_rate AS rate_2024,
       100*(b.turnout_rate-a.turnout_rate) AS change_pp
FROM turnout_metrics a JOIN turnout_metrics b USING(vintage,vtdkey,cntyvtd)
WHERE a.package='2022_general' AND b.package='2024_general';

-- Run after the spatial and demographic builds. From election DuckDB:
ATTACH 'data/processed/demographics/demographics.duckdb' AS demographics (READ_ONLY);
ATTACH 'data/processed/geography/spatial.duckdb' AS spatial (READ_ONLY);
LOAD spatial;

SELECT t.package, t.cntyvtd, t.registered, t.ballots,
       d.observation_year, d.measurement_type, d.population, d.voting_age_population,
       ST_Area(v.geometry) AS vtd_square_meters
FROM turnout t
JOIN spatial.geography.vtd v
  ON v.geography_vintage=t.vintage AND v.vtdkey=t.vtdkey
LEFT JOIN demographics.demographics.vtd_population_summary d
  ON d.geography_vintage=t.vintage AND d.vtdkey=t.vtdkey
WHERE t.package='2024_general'
ORDER BY t.vtdkey LIMIT 20;

SELECT county_fips, observation_year, geography_vintage, measurement_type,
       population, voting_age_population, occupied_units, vacant_units
FROM demographics.demographics.county_population_summary ORDER BY county_fips;

SELECT geographic_id AS county_fips, variable, label, universe, value,
       observation_year, measurement_type, margin_of_error
FROM demographics.demographics.observations
WHERE geographic_type='county' AND variable IN ('P0020002','P0020005')
ORDER BY county_fips, variable;

SELECT coverage_status, observation_year, measurement_type, count(*) AS vtds
FROM demographics.demographics.vtd_demographic_coverage GROUP BY ALL ORDER BY ALL;
