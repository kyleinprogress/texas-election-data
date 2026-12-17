# Analytical data dictionary

The standalone file is `data/processed/analytics/analytics.duckdb`. Open it
read-only. Use the catalog name `analytics` when attaching it. The public
schema is `analytics.analytics`.

| Relation | Grain and natural key |
|---|---|
| dim_election, coverage_summary | election_id, geography_vintage |
| dim_geography | geography_vintage, geography_level, geography_id |
| dim_office, dim_party, dim_metric | office_id, party_id, or metric_id respectively |
| dim_contest | contest_id (election_id and resource_id) |
| dim_candidate | candidate_id (contest_id and exact source_column) |
| dim_demographic_variable | dataset, variable |
| dim_comparison, available_comparisons | comparison_id, geography_vintage |
| dim_contest_comparison | baseline_contest, comparison_contest, geography_vintage |
| fact_turnout | package, vintage, vtdkey |
| fact_candidate_result | package, vintage, vtdkey, resource_id, source_column |
| fact_contest_result | election_id, geography_vintage, vtdkey, resource_id |
| fact_population | dataset, geographic_type, geography_vintage, geographic_id, variable |
| data_quality, fact_quality_flag | flag_id |
| vtd_summary | geography_vintage, geography_id |
| participation, vtd_election_summary, county_election_summary, statewide_election_summary | election_id, geography_vintage, geography_level, geography_id |
| contest_totals | contest_id, geography_vintage, geography_level, geography_id |
| candidate_totals and each geographic contest result view | candidate_id, geography_vintage, geography_level, geography_id |
| party_results | contest_id, party_id, geography_vintage, geography_level, geography_id |
| turnout_change, registration_change, participation_decomposition | comparison_id, geography_vintage, geography_level, geography_id |
| contest_change | baseline_contest, comparison_contest, party_id, geography_vintage, geography_level, geography_id |
| demographic_context | election_id, geography_vintage, geography_level, geography_id |
| demographic_category_shares | dataset, geography_vintage, geographic_id, variable |
| official_references | election, metric |
| map_turnout_metrics | election_id, nullable comparison_id, geography_vintage, geography_level, geography_id, metric_id |

`geography_id` is VTDKEY as text at VTD level, five-digit county FIPS at
county level, and `48` statewide. Election coverage is explicitly measured
against the compatible published geography, and candidate coverage against
the options present in the source resource. For unverified district or
local jurisdictions the presence of a row means the source reported that
record. An absent row does not imply zero votes or prove that a contest
was outside the jurisdiction.

Published facts retain source columns. `source_manifest`, `geo_provenance`
and `fact_population` preserve lineage. Standalone `provenance.json` records
source file fingerprints. The existing geometry file remains the geometry
system of record; the analytics database stores its keys and text metadata.
