SET schema = 'analytics.analytics';

CREATE MACRO ratio(n, d) AS (n::DOUBLE / nullif(d, 0));
CREATE MACRO complete_sum(x) AS (CASE WHEN count(x)=count(*) THEN sum(x) END);

CREATE TABLE dim_election AS
WITH extents AS (
    SELECT package AS election_id,vintage AS geography_vintage FROM fact_turnout
    UNION SELECT package,vintage FROM fact_candidate_result
), resources AS (
    SELECT election_id,count(*) AS published_resources,
           count(*) FILTER (WHERE status='imported') AS imported_resources
    FROM source_manifest GROUP BY election_id
)
SELECT e.*,m.election_date,year(m.election_date) AS election_year,
       CASE WHEN m.election_date IS NOT NULL THEN 'general' END AS election_type,
       m.election_cycle,m.source_url AS metadata_source,
       r.published_resources,r.imported_resources
FROM extents e LEFT JOIN election_metadata m USING(election_id)
LEFT JOIN resources r USING(election_id);

CREATE TABLE dim_geography AS
SELECT geography_vintage,'vtd' AS geography_level,vtdkey::VARCHAR AS geography_id,vtdkey,
       county_fips,cntyvtd,vtd AS display_name FROM geo_vtd
UNION ALL
SELECT geography_vintage,'county',county_fips,NULL,county_fips,NULL,name FROM geo_county
UNION ALL
SELECT DISTINCT geography_vintage,'state','48',NULL,NULL,NULL,'Texas' FROM geo_county;

CREATE TABLE dim_contest AS
WITH coverage AS (
    SELECT package AS election_id,resource_id,min(contest) AS contest_title,
           count(DISTINCT contest) AS source_title_count,count(DISTINCT source_column) AS candidate_count,
           count(DISTINCT (vintage,vtdkey)) AS reporting_vtds
    FROM fact_candidate_result GROUP BY ALL
)
SELECT c.*,c.election_id||':'||c.resource_id AS contest_id,
       coalesce(m.office_id, CASE
          WHEN regexp_matches(c.contest_title,'(?i)^U[.]?S[.]? Representative') THEN 'us_house'
          WHEN c.contest_title ILIKE 'State Senator%' THEN 'state_senate'
          WHEN c.contest_title ILIKE 'State Representative%' THEN 'state_house'
          WHEN c.contest_title ILIKE 'U.S. Senator%' THEN 'us_senate'
          WHEN regexp_matches(c.contest_title,'(?i)supreme court|court of criminal appeals') THEN 'statewide_judicial'
          WHEN regexp_matches(c.contest_title,'(?i)^(railroad commissioner|comptroller|commissioner of (agriculture|the general land office))') THEN 'statewide_executive'
          WHEN regexp_matches(c.contest_title,'(?i)^proposition') THEN 'ballot_measure'
          WHEN c.contest_title ILIKE '%district judge%' THEN 'local_judicial'
          WHEN c.contest_title ILIKE '%county%' THEN 'county_office'
          ELSE 'unclassified' END) AS office_id,
       try_cast(nullif(regexp_extract(c.contest_title,'(?i)district[.]? +([0-9]+)',1),'') AS INTEGER) AS district_number,
       try_cast(nullif(regexp_extract(c.contest_title,'(?i)(?:place|pl[.]) *([0-9]+)',1),'') AS INTEGER) AS judicial_place,
       CASE WHEN m.resource_id IS NOT NULL THEN 'state'
            WHEN regexp_matches(c.contest_title,'(?i)^(U[.]?S[.]? Representative|State Senator|State Representative)') THEN 'district'
            ELSE 'unverified' END AS jurisdiction_type,
       CASE WHEN m.resource_id IS NOT NULL THEN '48' END AS jurisdiction_id,
       CASE WHEN m.resource_id IS NOT NULL THEN 'single_selection' ELSE 'unverified' END AS selection_rule,
       CASE WHEN m.resource_id IS NOT NULL THEN 'verified' ELSE 'provisional' END AS metadata_status,
       m.comparison_group,m.source_url AS metadata_source,s.source_url
FROM coverage c LEFT JOIN contest_metadata m USING(election_id,resource_id)
LEFT JOIN source_manifest s USING(election_id,resource_id);

CREATE TABLE dim_candidate AS
WITH candidates AS (
    SELECT package AS election_id,resource_id,source_column,min(candidate_label) AS candidate_label,
           min(candidate_code) AS provisional_code
    FROM fact_candidate_result GROUP BY ALL
)
SELECT c.*,c.election_id||':'||c.resource_id AS contest_id,
       c.election_id||':'||c.resource_id||':'||c.source_column AS candidate_id,
       coalesce(m.full_name,c.candidate_label) AS display_name,m.full_name,m.party_id,
       coalesce(c.provisional_code='W',false) AS write_in,NULL::BOOLEAN AS is_independent,
       CASE WHEN m.source_column IS NOT NULL THEN 'verified' ELSE 'provisional' END AS metadata_status,
       m.source_url AS metadata_source
FROM candidates c LEFT JOIN candidate_metadata m USING(election_id,resource_id,source_column);

CREATE VIEW dim_office AS SELECT DISTINCT office_id FROM dim_contest;

CREATE TABLE participation AS
WITH turnout AS (
    SELECT f.package AS election_id,f.vintage AS geography_vintage,
           CASE WHEN grouping(f.vtdkey)=0 THEN 'vtd' WHEN grouping(g.county_fips)=0 THEN 'county' ELSE 'state' END AS geography_level,
           coalesce(f.vtdkey::VARCHAR,g.county_fips,'48') AS geography_id,
           f.vtdkey,g.county_fips,complete_sum(registered) AS registered_voters,complete_sum(ballots) AS ballots_cast,
           count(*) AS reporting_vtds,count(*) FILTER (WHERE ballots>registered) AS warning_count,
           count(*) FILTER (WHERE registered IS NULL OR ballots IS NULL) AS missing_observations
    FROM fact_turnout f JOIN geo_vtd g ON f.vintage=g.geography_vintage AND f.vtdkey=g.vtdkey
    GROUP BY GROUPING SETS ((f.package,f.vintage,f.vtdkey,g.county_fips),(f.package,f.vintage,g.county_fips),(f.package,f.vintage))
), expected AS (
    SELECT geography_vintage,'vtd' AS geography_level,vtdkey::VARCHAR AS geography_id,1 AS expected_vtds FROM geo_vtd
    UNION ALL SELECT geography_vintage,'county',county_fips,count(*) FROM geo_vtd GROUP BY ALL
    UNION ALL SELECT geography_vintage,'state','48',count(*) FROM geo_vtd GROUP BY geography_vintage
)
SELECT t.*,x.expected_vtds,ratio(ballots_cast,registered_voters) AS turnout_rate,
       registered_voters-ballots_cast AS nonvoter_count,
       CASE WHEN t.reporting_vtds <> x.expected_vtds OR missing_observations<>0 THEN 'incomplete'
            ELSE 'complete' END AS coverage_status
FROM turnout t JOIN expected x USING(geography_vintage,geography_level,geography_id);

CREATE VIEW vtd_election_summary AS SELECT * FROM participation WHERE geography_level='vtd';
CREATE VIEW county_election_summary AS
SELECT p.*,r.official AS official_registered_voters,b.official AS official_ballots_cast,
       p.registered_voters-r.official AS registration_difference,p.ballots_cast-b.official AS ballot_difference,
       r.source_url AS official_registration_source,b.source_url AS official_ballots_source,
       r.retrieved_at AS official_registration_retrieved_at,b.retrieved_at AS official_ballots_retrieved_at,
       CASE WHEN (r.official IS NOT NULL AND registration_difference<>0)
                  OR (b.official IS NOT NULL AND ballot_difference<>0) THEN 'WARN'
            WHEN r.official IS NULL OR b.official IS NULL OR registration_difference IS NULL
                  OR ballot_difference IS NULL THEN 'NOT_VERIFIED' ELSE 'PASS' END AS reconciliation_status
FROM participation p
LEFT JOIN official_references r ON p.election_id=r.election AND r.metric='county_registered:'||right(p.county_fips,3)
LEFT JOIN official_references b ON p.election_id=b.election AND b.metric='county_ballots:'||right(p.county_fips,3)
WHERE p.geography_level='county';
CREATE VIEW statewide_election_summary AS
SELECT p.*,r.official AS official_registered_voters,b.official AS official_ballots_cast,
       p.registered_voters-r.official AS registration_difference,p.ballots_cast-b.official AS ballot_difference,
       r.source_url AS official_registration_source,b.source_url AS official_ballots_source,
       r.retrieved_at AS official_registration_retrieved_at,b.retrieved_at AS official_ballots_retrieved_at,
       CASE WHEN r.official IS NULL OR b.official IS NULL THEN 'NOT_VERIFIED'
            WHEN registration_difference IS NULL OR ballot_difference IS NULL THEN 'NOT_VERIFIED'
            WHEN registration_difference=0 AND ballot_difference=0 THEN 'PASS' ELSE 'WARN' END AS reconciliation_status
FROM participation p
LEFT JOIN official_references r ON p.election_id=r.election AND r.metric='registered'
LEFT JOIN official_references b ON p.election_id=b.election AND b.metric='ballots'
WHERE p.geography_level='state';

CREATE TABLE fact_contest_result AS
SELECT f.package AS election_id,f.resource_id,f.vintage AS geography_vintage,f.vtdkey,
       complete_sum(f.votes) AS contest_votes,count(*) AS reporting_candidates,
       count(*) FILTER (WHERE f.votes IS NULL) AS null_votes,
       CASE WHEN count(f.votes) FILTER (WHERE d.party_id='D')=count(*) FILTER (WHERE d.party_id='D')
            THEN sum(f.votes) FILTER (WHERE d.party_id='D') END AS democratic_votes,
       CASE WHEN count(f.votes) FILTER (WHERE d.party_id='R')=count(*) FILTER (WHERE d.party_id='R')
            THEN sum(f.votes) FILTER (WHERE d.party_id='R') END AS republican_votes
FROM fact_candidate_result f LEFT JOIN dim_candidate d
ON f.package=d.election_id AND f.resource_id=d.resource_id AND f.source_column=d.source_column
GROUP BY ALL;

CREATE TABLE contest_totals AS
WITH totals AS (
    SELECT f.election_id,f.resource_id,f.geography_vintage,
        CASE WHEN grouping(f.vtdkey)=0 THEN 'vtd' WHEN grouping(g.county_fips)=0 THEN 'county' ELSE 'state' END AS geography_level,
        coalesce(f.vtdkey::VARCHAR,g.county_fips,'48') AS geography_id,f.vtdkey,g.county_fips,
        complete_sum(f.contest_votes) AS reported_contest_votes,
        complete_sum(f.democratic_votes) AS democratic_votes,
        complete_sum(f.republican_votes) AS republican_votes,
        complete_sum(t.ballots_cast) AS reporting_ballots,count(*) AS reporting_vtds,
        count(*) FILTER (WHERE f.contest_votes IS NULL OR f.reporting_candidates<>c.candidate_count) AS incomplete_vtds,
        count(*) FILTER (WHERE f.contest_votes>t.ballots_cast) AS warning_count
    FROM fact_contest_result f JOIN geo_vtd g USING(geography_vintage,vtdkey)
    JOIN dim_contest c USING(election_id,resource_id)
    LEFT JOIN vtd_election_summary t USING(election_id,geography_vintage,vtdkey)
    GROUP BY GROUPING SETS ((f.election_id,f.resource_id,f.geography_vintage,f.vtdkey,g.county_fips),
                            (f.election_id,f.resource_id,f.geography_vintage,g.county_fips),
                            (f.election_id,f.resource_id,f.geography_vintage))
)
SELECT a.*,c.contest_id,c.selection_rule,
       CASE WHEN a.incomplete_vtds>0 THEN 'incomplete'
            WHEN c.jurisdiction_type<>'state' THEN 'jurisdiction_unverified'
            WHEN a.reporting_vtds=p.expected_vtds THEN 'complete'
            ELSE 'incomplete' END AS coverage_status,
       CASE WHEN a.incomplete_vtds=0 THEN a.reported_contest_votes END AS contest_votes,
       CASE WHEN c.selection_rule='single_selection' AND coverage_status='complete'
            THEN ratio(contest_votes,reporting_ballots) END AS contest_participation_rate,
       CASE WHEN c.selection_rule='single_selection' AND coverage_status='complete'
            THEN reporting_ballots-contest_votes END AS contest_ballot_gap,
       CASE WHEN a.incomplete_vtds=0
            THEN 100*ratio(republican_votes-democratic_votes,republican_votes+democratic_votes) END AS two_party_margin_pp
FROM totals a JOIN dim_contest c USING(election_id,resource_id)
LEFT JOIN participation p USING(election_id,geography_vintage,geography_level,geography_id);

CREATE TABLE candidate_totals AS
WITH totals AS (
    SELECT f.package AS election_id,f.resource_id,f.source_column,f.vintage AS geography_vintage,
        CASE WHEN grouping(f.vtdkey)=0 THEN 'vtd' WHEN grouping(g.county_fips)=0 THEN 'county' ELSE 'state' END AS geography_level,
        coalesce(f.vtdkey::VARCHAR,g.county_fips,'48') AS geography_id,
        complete_sum(f.votes) AS reported_candidate_votes,count(*) AS candidate_reporting_vtds
    FROM fact_candidate_result f JOIN geo_vtd g ON f.vintage=g.geography_vintage AND f.vtdkey=g.vtdkey
    GROUP BY GROUPING SETS ((f.package,f.resource_id,f.source_column,f.vintage,f.vtdkey,g.county_fips),
                            (f.package,f.resource_id,f.source_column,f.vintage,g.county_fips),
                            (f.package,f.resource_id,f.source_column,f.vintage))
)
SELECT a.*,c.contest_id,d.candidate_id,d.display_name,d.party_id,d.write_in,
       c.contest_votes,c.reporting_ballots,c.reporting_vtds,c.warning_count,c.contest_ballot_gap,c.contest_participation_rate,
       CASE WHEN a.candidate_reporting_vtds=c.reporting_vtds THEN reported_candidate_votes END AS candidate_votes,
       ratio(candidate_votes,c.contest_votes) AS candidate_vote_share,
       CASE WHEN candidate_votes IS NULL THEN 'incomplete' ELSE c.coverage_status END AS coverage_status
FROM totals a JOIN contest_totals c USING(election_id,resource_id,geography_vintage,geography_level,geography_id)
JOIN dim_candidate d USING(election_id,resource_id,source_column);

CREATE VIEW vtd_contest_results AS SELECT * FROM candidate_totals WHERE geography_level='vtd';
CREATE VIEW county_contest_results AS SELECT * FROM candidate_totals WHERE geography_level='county';
CREATE VIEW statewide_contest_results AS
SELECT a.*,r.official AS official_candidate_votes,c.official AS official_contest_votes,
       a.candidate_votes-r.official AS candidate_difference,a.contest_votes-c.official AS contest_difference,
       CASE WHEN r.official IS NULL OR a.candidate_votes IS NULL THEN 'NOT_VERIFIED'
            WHEN candidate_difference=0 THEN 'PASS' ELSE 'WARN' END AS candidate_reconciliation_status,
       CASE WHEN c.official IS NULL OR a.contest_votes IS NULL THEN 'NOT_VERIFIED'
            WHEN contest_difference=0 THEN 'PASS' ELSE 'WARN' END AS contest_reconciliation_status,
       r.source_url AS official_candidate_source,c.source_url AS official_contest_source,
       r.retrieved_at AS official_candidate_retrieved_at,c.retrieved_at AS official_contest_retrieved_at
FROM candidate_totals a
LEFT JOIN official_references r ON a.election_id=r.election AND r.metric='candidate:'||a.resource_id||'|'||a.source_column
LEFT JOIN official_references c ON a.election_id=c.election AND c.metric='contest:'||a.resource_id
WHERE a.geography_level='state';

CREATE VIEW party_results AS
WITH parties AS (
    SELECT election_id,resource_id,contest_id,geography_vintage,geography_level,geography_id,party_id,
           complete_sum(candidate_votes) AS party_votes,max(contest_votes) AS contest_votes,
           max(warning_count) AS warning_count,min(coverage_status) AS coverage_status
    FROM candidate_totals WHERE party_id IS NOT NULL GROUP BY ALL
)
SELECT a.*,ratio(party_votes,a.contest_votes) AS party_vote_share,
       CASE WHEN party_id IN ('D','R') THEN ratio(party_votes,republican_votes+democratic_votes) END AS two_party_vote_share,
       t.two_party_margin_pp
FROM parties a JOIN contest_totals t USING(election_id,resource_id,contest_id,geography_vintage,geography_level,geography_id);

CREATE TABLE dim_comparison AS
WITH elections AS (
    SELECT *,lag(election_id) OVER (PARTITION BY geography_vintage ORDER BY election_date,election_id) AS previous,
           lag(election_id) OVER (PARTITION BY geography_vintage,election_cycle ORDER BY election_date,election_id) AS previous_cycle
    FROM dim_election WHERE election_date IS NOT NULL
)
SELECT a.election_id||'--'||b.election_id AS comparison_id,a.election_id AS baseline_election,
       b.election_id AS comparison_election,a.geography_vintage,
       a.election_cycle=b.election_cycle AS same_cycle,
       a.election_id IN (b.previous,b.previous_cycle) AS is_default,
       CASE WHEN same_cycle THEN 'comparable_with_limitations' ELSE 'descriptive_cross_cycle' END AS classification
FROM elections a JOIN elections b USING(geography_vintage)
WHERE a.election_date<b.election_date;

CREATE VIEW available_comparisons AS SELECT * FROM dim_comparison;

CREATE VIEW turnout_change AS
SELECT c.*,g.geography_level,g.geography_id,g.vtdkey,g.county_fips,
       a.registered_voters AS baseline_registered,b.registered_voters AS comparison_registered,
       a.ballots_cast AS baseline_ballots,b.ballots_cast AS comparison_ballots,
       a.turnout_rate AS baseline_turnout,b.turnout_rate AS comparison_turnout,
       coalesce(a.coverage_status,'missing') AS baseline_coverage,coalesce(b.coverage_status,'missing') AS comparison_coverage,
       a.warning_count AS baseline_warning_count,b.warning_count AS comparison_warning_count,
       baseline_coverage='complete' AND comparison_coverage='complete' AS eligible,
       CASE WHEN eligible THEN comparison_registered-baseline_registered END AS registration_change_count,
       100*ratio(registration_change_count,baseline_registered) AS registration_change_pct,
       CASE WHEN eligible THEN comparison_ballots-baseline_ballots END AS ballot_change_count,
       100*ratio(ballot_change_count,baseline_ballots) AS ballot_change_pct,
       CASE WHEN eligible THEN 100*(comparison_turnout-baseline_turnout) END AS turnout_change_pp
FROM dim_comparison c JOIN dim_geography g USING(geography_vintage)
LEFT JOIN participation a ON a.election_id=c.baseline_election AND a.geography_vintage=g.geography_vintage
    AND a.geography_level=g.geography_level AND a.geography_id=g.geography_id
LEFT JOIN participation b ON b.election_id=c.comparison_election AND b.geography_vintage=g.geography_vintage
    AND b.geography_level=g.geography_level AND b.geography_id=g.geography_id;

CREATE VIEW registration_change AS SELECT * FROM turnout_change;

CREATE VIEW participation_decomposition AS
SELECT *,registration_change_count*(baseline_turnout+comparison_turnout)/2 AS registration_component,
       (comparison_turnout-baseline_turnout)*(baseline_registered+comparison_registered)/2 AS turnout_component,
       ballot_change_count-registration_component-turnout_component AS residual
FROM turnout_change;

CREATE TABLE dim_contest_comparison AS
SELECT p.*,a.contest_id AS baseline_contest,b.contest_id AS comparison_contest,a.comparison_group,
       'reviewed_same_office_and_seat' AS contest_compatibility
FROM dim_comparison p JOIN dim_contest a ON a.election_id=p.baseline_election
JOIN dim_contest b ON b.election_id=p.comparison_election AND b.comparison_group=a.comparison_group;

CREATE VIEW contest_change AS
WITH pairs AS (
    SELECT c.*,a.party_id,a.geography_level,a.geography_id
    FROM dim_contest_comparison c JOIN party_results a ON a.contest_id=c.baseline_contest AND a.geography_vintage=c.geography_vintage
    UNION
    SELECT c.*,a.party_id,a.geography_level,a.geography_id
    FROM dim_contest_comparison c JOIN party_results a ON a.contest_id=c.comparison_contest AND a.geography_vintage=c.geography_vintage
)
SELECT p.*,a.party_vote_share AS baseline_share,b.party_vote_share AS comparison_share,
       a.contest_votes AS baseline_contest_votes,b.contest_votes AS comparison_contest_votes,
       a.two_party_margin_pp AS baseline_margin_pp,b.two_party_margin_pp AS comparison_margin_pp,
       a.coverage_status AS baseline_coverage,b.coverage_status AS comparison_coverage,
       a.warning_count AS baseline_warning_count,b.warning_count AS comparison_warning_count,
       coalesce(a.coverage_status='complete' AND b.coverage_status='complete'
           AND a.party_vote_share IS NOT NULL AND b.party_vote_share IS NOT NULL,false) AS eligible,
       CASE WHEN eligible THEN 100*(b.party_vote_share-a.party_vote_share) END AS vote_share_change_pp,
       CASE WHEN eligible THEN b.two_party_margin_pp-a.two_party_margin_pp END AS vote_margin_change_pp
FROM pairs p
LEFT JOIN party_results a ON p.baseline_contest=a.contest_id AND p.party_id=a.party_id AND p.geography_vintage=a.geography_vintage
    AND p.geography_level=a.geography_level AND p.geography_id=a.geography_id
LEFT JOIN party_results b ON p.comparison_contest=b.contest_id AND p.party_id=b.party_id AND p.geography_vintage=b.geography_vintage
    AND p.geography_level=b.geography_level AND p.geography_id=b.geography_id;

CREATE VIEW vtd_summary AS
WITH flags AS (
    SELECT geography_vintage,vtdkey,count(*) AS geometry_warning_count
    FROM fact_quality_flag WHERE metric_category='geometry' AND status='WARN' AND vtdkey IS NOT NULL GROUP BY ALL
)
SELECT g.*,coalesce(f.geometry_warning_count,0) AS geometry_warning_count,p.observed_on AS demographic_observed_on,p.measurement_type,
       p.population AS population_2020,p.voting_age_population AS voting_age_population_2020,
       p.population-p.voting_age_population AS under_18_population_2020,
       ratio(p.voting_age_population,p.population) AS voting_age_population_share,
       CASE WHEN p.population IS NULL THEN 'missing' WHEN p.population=0 THEN 'zero_population' ELSE 'covered' END AS demographic_status
FROM dim_geography g LEFT JOIN population_baseline p USING(geography_vintage,vtdkey)
LEFT JOIN flags f USING(geography_vintage,vtdkey)
WHERE g.geography_level='vtd';

CREATE VIEW demographic_context AS
WITH quality AS (
    SELECT g.geography_vintage,
           CASE WHEN grouping(g.vtdkey)=0 THEN 'vtd' WHEN grouping(g.county_fips)=0 THEN 'county' ELSE 'state' END AS geography_level,
           coalesce(g.vtdkey::VARCHAR,g.county_fips,'48') AS geography_id,count(*) AS demographic_warning_count
    FROM fact_quality_flag q JOIN geo_vtd g ON q.vtdkey=g.vtdkey AND q.county_fips=g.county_fips
    WHERE q.metric_category='demographic' AND q.status='WARN'
    GROUP BY GROUPING SETS((g.geography_vintage,g.vtdkey,g.county_fips),(g.geography_vintage,g.county_fips),(g.geography_vintage))
), pop AS (
    SELECT geography_vintage,'vtd' AS geography_level,vtdkey::VARCHAR AS geography_id,observed_on,
        measurement_type,population,voting_age_population FROM population_baseline
    UNION ALL
    SELECT geography_vintage,'county',g.county_fips,p.observed_on,p.measurement_type,
           complete_sum(p.population),complete_sum(p.voting_age_population)
    FROM geo_vtd g LEFT JOIN population_baseline p USING(geography_vintage,vtdkey) GROUP BY ALL
    UNION ALL
    SELECT geography_vintage,'state','48',p.observed_on,p.measurement_type,
           complete_sum(p.population),complete_sum(p.voting_age_population)
    FROM geo_vtd g LEFT JOIN population_baseline p USING(geography_vintage,vtdkey) GROUP BY ALL
)
SELECT t.*,coalesce(q.demographic_warning_count,0) AS demographic_warning_count,p.observed_on AS demographic_observed_on,p.measurement_type,p.population AS population_2020,
       p.voting_age_population AS voting_age_population_2020,
       p.population-p.voting_age_population AS under_18_population_2020,
       ratio(p.voting_age_population,p.population) AS voting_age_population_share,
       ratio(t.registered_voters,p.voting_age_population) AS registered_per_2020_vap,
       ratio(t.ballots_cast,p.voting_age_population) AS ballots_per_2020_vap,
       CASE WHEN p.population IS NULL THEN 'missing' WHEN p.population=0 THEN 'zero_population' ELSE 'covered' END AS demographic_status
FROM participation t LEFT JOIN pop p USING(geography_vintage,geography_level,geography_id)
LEFT JOIN quality q USING(geography_vintage,geography_level,geography_id);

CREATE VIEW demographic_category_shares AS
SELECT o.*,ratio(o.value,CASE WHEN o.universe='Population age 18 and older'
                              THEN p.voting_age_population ELSE p.population END) AS demographic_category_share
FROM fact_population o JOIN population_baseline p USING(geography_vintage,vtdkey)
WHERE o.geographic_type='vtd';

CREATE VIEW coverage_summary AS
SELECT e.*,s.expected_vtds,s.reporting_vtds,s.coverage_status,
       d.covered AS demographic_vtds,d.zero_population AS zero_population_vtds
FROM dim_election e LEFT JOIN statewide_election_summary s USING(election_id,geography_vintage)
LEFT JOIN (SELECT geography_vintage,count(population_2020) AS covered,
                  count(*) FILTER(WHERE demographic_status='zero_population') AS zero_population
           FROM vtd_summary GROUP BY geography_vintage) d USING(geography_vintage);

CREATE VIEW data_quality AS SELECT * FROM fact_quality_flag;

CREATE VIEW map_turnout_metrics AS
SELECT p.geography_vintage,p.geography_level,p.geography_id,p.election_id,
       NULL::VARCHAR AS contest_id,NULL::VARCHAR AS comparison_id,
       m.metric_id,m.metric_value,d.unit,NULL::DOUBLE AS baseline_value,NULL::DOUBLE AS comparison_value,
       p.coverage_status,CASE WHEN p.warning_count>0 THEN 'WARN'
            WHEN p.coverage_status<>'complete' THEN 'NOT_VERIFIED'
            WHEN m.metric_value IS NULL THEN 'NOT_APPLICABLE' ELSE 'PASS' END AS quality_status
FROM participation p
CROSS JOIN LATERAL (VALUES ('registered_voters',p.registered_voters),('ballots_cast',p.ballots_cast),
                           ('turnout_rate',p.turnout_rate),('nonvoter_count',p.nonvoter_count)) m(metric_id,metric_value)
JOIN dim_metric d USING(metric_id)
UNION ALL
SELECT geography_vintage,geography_level,geography_id,comparison_election,NULL,comparison_id,
       'turnout_change_pp',turnout_change_pp,'percentage points',baseline_turnout,comparison_turnout,
       CASE WHEN eligible THEN 'complete' ELSE 'incomplete' END,
       CASE WHEN coalesce(baseline_warning_count,0)+coalesce(comparison_warning_count,0)>0 THEN 'WARN'
            WHEN NOT eligible THEN 'NOT_VERIFIED' WHEN turnout_change_pp IS NULL THEN 'NOT_APPLICABLE' ELSE 'PASS' END
FROM turnout_change;
