# Texas demographic baseline

**WARN**. Published 2020 Census population on TLC 2024 VTDs.

- VTD coverage: 9,712 / 9,712.
- VTDs with explicitly reported zero population: 322.
- Comparable statewide population: 29145505.
- Comparable statewide voting-age population: 21866700.
- Nonmatching reconciliation rows: 0.

The VTD source supplies total population, age 18 and older, and TLC race
and ethnicity categories for both universes. Under-18 counts are derived by
subtraction. The 2020 Census Texas PL summary provides state and county
race, ethnicity and housing occupancy counts. These are enumerated counts
with Census disclosure avoidance, not ACS estimates. Categories can
overlap. VAP does not imply citizenship, registration or voting.

The alignment uses published VTD counts and checks VTDKEY, county FIPS and
VTD identifier against the verified spatial layer. No custom weights or
crosswalk were used. Block-level lineage is unverified. ACS, CVAP and VTD
housing are outside this build and require separately reviewed sources or
alignment methodology.

Sources: [Texas Legislative Council](https://data.capitol.texas.gov/dataset/vtds) and [U.S. Census Bureau](https://www.census.gov/programs-surveys/decennial-census/about/rdo/summary-files.2020.html).
The JSON and CSVs carry checksums, geographic coverage, and reference differences.
