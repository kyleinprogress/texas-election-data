# Election data sources

Keep SOS official results and TLC standardized results as separate data
layers. Use SOS certified returns as the primary source for official statewide
and county contest totals where available. Identify SOS registration and
turnout statistics by their published definitions and reporting snapshots.
Use TLC as the primary source for VTD analysis and historical comparisons
on its documented standardized geography.

Retain the source, election, geography vintage, and reconciliation status
in analytical outputs. Preserve both sets of figures and their differences.
Use TLC counts as published, without scaling them to SOS totals.

The audit currently exposes VTD flags in CSV and JSON. The analytical layer
should expose them in DuckDB, keyed by election, geography vintage, VTD key,
contest resource where applicable, and flag type. Keep the underlying records
available when an analysis excludes flagged observations.

## Nonblocking research

- **Hays County, 2020, VTD 2090435.** Compare the 2,911 ballots and 939
  registrations in TLC with the county canvass, registration snapshot, and
  available precinct-to-VTD documentation. Record the source of any difference.
- **Brazos County, 2024, VTD 0410027.** Compare the 2,451 reported TLC ballots
  with county canvass turnout and the 2,814 presidential votes. Check whether
  precinct coverage or turnout definitions explain the repeated contest flags.

See the [three-way reconciliation](../reports/audit/source-discrepancies.md).
The next geospatial check is to verify all 9,712 identifiers against the
physical TLC 2024 VTD boundary file before joining election data.
