-- Open data/processed/analytics/analytics.duckdb read-only.
SELECT election_id,registered_voters,ballots_cast,turnout_rate,official_ballots_cast
FROM analytics.analytics.statewide_election_summary ORDER BY election_id;

SELECT county_fips,registration_change_count,registration_change_pct,turnout_change_pp
FROM analytics.analytics.turnout_change
WHERE comparison_id='2018_general--2022_general' AND geography_level='county'
ORDER BY county_fips;

SELECT geography_id,turnout_change_pp,baseline_warning_count,comparison_warning_count
FROM analytics.analytics.turnout_change
WHERE comparison_id='2020_general--2024_general' AND geography_level='vtd'
ORDER BY vtdkey;

SELECT county_fips,ballot_change_count,registration_component,turnout_component,residual
FROM analytics.analytics.participation_decomposition
WHERE comparison_id='2018_general--2022_general' AND geography_level='county'
ORDER BY county_fips;

SELECT election_id,geography_id AS county_fips,display_name,candidate_votes,candidate_vote_share
FROM analytics.analytics.county_contest_results
WHERE geography_id='48201' AND election_id='2024_general'
ORDER BY contest_id,candidate_id;

SELECT comparison_group,party_id,baseline_share,comparison_share,vote_share_change_pp
FROM analytics.analytics.contest_change WHERE geography_level='state' AND eligible
ORDER BY comparison_group,party_id;

SELECT election_id,ballots_cast,turnout_rate,population_2020,voting_age_population_2020,
       demographic_observed_on,ballots_per_2020_vap
FROM analytics.analytics.demographic_context WHERE vtdkey=1221 ORDER BY election_id;

SELECT flag_type,description,status,observed_value,reference_value
FROM analytics.analytics.data_quality WHERE vtdkey=1221 ORDER BY flag_id;

SELECT m.*,g.vtdkey,g.cntyvtd
FROM analytics.analytics.map_turnout_metrics m
JOIN analytics.analytics.dim_geography g USING(geography_vintage,geography_level,geography_id)
WHERE m.geography_level='vtd' AND m.election_id='2024_general' AND m.metric_id='turnout_rate'
ORDER BY g.vtdkey;
