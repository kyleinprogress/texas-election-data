# Unified analytical data audit

Structural validation: **PASS**. Source warnings remain queryable.

## Source facts and dimensions

- fact_turnout: 38,848
- fact_candidate_result: 2,403,560
- fact_contest_result: 998,995
- fact_population: 141,833
- geo_vtd: 9,712
- geo_county: 254
- dim_candidate: 3,081
- dim_contest: 1,531
- fact_quality_flag: 1,244

## Reconciliation and coverage

- 2018_general: 9712/9712 VTDs, 425/429 imported resources.
- 2020_general: 9712/9712 VTDs, 348/348 imported resources.
- 2022_general: 9712/9712 VTDs, 447/449 imported resources.
- 2024_general: 9712/9712 VTDs, 315/317 imported resources.
- 2018_general: TLC minus official reported turnout 30075; WARN.
- 2020_general: TLC minus official reported turnout 40283; WARN.
- 2022_general: TLC minus official reported turnout 40139; WARN.
- 2024_general: TLC minus official reported turnout 72124; WARN.

## Metrics, comparisons and warnings

29 metrics, 6 participation pairs, 4 reviewed contest pairs, 30 verified party assignments.
Source-specific warnings remain in the quality table. Participation and contest summaries expose scoped outlier counts; neither geometry repairs nor demographic label warnings change vote totals.

Demographic counts describe April 1, 2020 on TLC 2024 VTDs. Unknown candidate parties, district equivalence and selection rules remain unverified. No estimates of individual behavior are made.

## Validation checks and performance

- PASS · fact_turnout_unique
- PASS · fact_candidate_result_unique
- PASS · dim_geography_unique
- PASS · dim_candidate_unique
- PASS · dim_contest_unique
- PASS · dim_comparison_unique
- PASS · dim_contest_comparison_unique
- PASS · fact_quality_flag_unique
- PASS · population_baseline_unique
- PASS · fact_population_unique
- PASS · dim_party_unique
- PASS · dim_metric_unique
- PASS · fact_turnout_geography
- PASS · fact_candidate_result_geography
- PASS · publication_presence
- PASS · county_geography
- PASS · contest_candidate_reference
- PASS · source_resource_counts
- PASS · demographic_coverage
- PASS · missing_demographic_metadata
- PASS · participation_join_cardinality
- PASS · candidate_join_cardinality
- PASS · turnout_formula
- PASS · county_weighted_totals
- PASS · state_weighted_totals
- PASS · candidate_vote_share
- PASS · party_references
- PASS · write_in_party
- PASS · vote_share_sum
- PASS · party_share_formula
- PASS · participation_comparisons
- PASS · decomposition
- PASS · comparison_order
- PASS · source_exact_fact_turnout
- PASS · source_exact_fact_candidate_result
- PASS · source_exact_source_manifest
- PASS · source_exact_geo_vtd
- PASS · source_exact_geo_county
- PASS · source_exact_geo_provenance
- PASS · source_exact_fact_population
- PASS · source_exact_population_baseline
- PASS · source_exact_dim_demographic_variable
- PASS · source_exact_demographic_quality

| Query | First run ms | Best warm ms | Rows |
|---|---:|---:|---:|
| statewide turnout | 6.573 | 6.628 | 4 |
| county turnout change | 10.734 | 8.39 | 254 |
| VTD turnout map | 5.494 | 4.28 | 9712 |
| VTD turnout change | 15.003 | 16.257 | 9712 |
| statewide candidate totals | 9.458 | 10.968 | 5 |
| VTD candidate shares | 535.009 | 522.107 | 48560 |
| county VTD drilldown | 6.1 | 3.903 | 109 |
| single VTD history | 2.155 | 1.69 | 4 |
| demographic context | 14.914 | 17.104 | 9712 |
| quality lookup | 4.436 | 2.51 | 61 |

Exported 20 Parquet files. Sizes and schemas are in the export inventory.

The layer is intended for descriptive exploration. Review metric eligibility, source provenance and coverage before presenting figures as comparable.
