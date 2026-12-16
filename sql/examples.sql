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
