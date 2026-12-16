# Three-way source reconciliation

All 1,535 published resources matched the checksum and record multiset of
their cached TLC payload. The comparison uses raw geographic keys, exact
candidate source columns, counts and nulls. All 853 turnout flags also occur
in the raw inputs. Official-reference comparisons are in reconciliation.csv.
The comparison isolates the observed differences upstream of DuckDB for
these resources. It cannot explain how TLC created a specific source value.

| Flag | Records | Summed excess | Excess of 1–3 | Maximum | VTDs flagged across elections |
|---|---:|---:|---:|---:|---:|
| Ballots above registered | 66 | 3,767 | 48 | 1,972 | 3 |
| Contest votes above ballots | 787 | 5,566 | 543 | 363 | 1 |

The first flag affects 0.17% of 38,848 turnout rows. The 2020 Hays County
VTD `2090435` accounts for 1,972 of the 3,767 excess ballots. It has
2,911 reported ballots and 939 registrations. Other concentrations by county
include Collin (631), Fort Bend (377) and Smith (254).

All 20 contest/turnout flags in 2024 are in Brazos County. Ten share VTD
`0410027`, where the presidential total of 2,814 exceeds the reported
2,451 ballots by 363. Brazos accounts for 3,152 of the 5,566 summed
contest/VTD excess across elections. Summing across contests can count
the same underlying ballots multiple times. The concentration across
several contests at one VTD warrants checking the linked turnout value.

| Election | TLC minus SOS registered | TLC minus SOS turnout |
|---|---:|---:|
| 2018 General | −4,213 | +30,075 |
| 2020 General | +4,588 | +40,283 |
| 2022 General | +41,222 | +40,139 |
| 2024 General | +62,586 | +72,124 |

TLC describes allocating registration and votes to census blocks and using
allocated returns to distribute turnout in its
[2021 redistricting methodology](https://redistricting.capitol.texas.gov/docs/pubs/data_for_2021_redistricting.pdf#page=22).
That documents a plausible class of source effects. It does not identify the
cause for individual 2024-vintage records. The published method distributes a
fixed precinct pool, so the statewide gaps should not be attributed to
rounding alone without further evidence. The large localized outliers also
need source-specific explanations. Compare the Hays and Brazos examples
with county canvasses and ask TLC which registration snapshots and turnout
inputs were used. Record any definition or coverage differences before
using TLC turnout as an official statewide total.

Use the shared 2024 VTD key space for comparison only after confirming the
matching boundary vintage. Keep flagged VTDs identifiable and exclude the
unverified Spanish surname turnout field from derived metrics.
