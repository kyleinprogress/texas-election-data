# Quality and provenance

`data_quality` consolidates the source import manifest, election audit and
turnout outliers, official-reference differences, geography diagnostics and
demographic labels. File-based findings are snapshots from the supplied
audit inputs. An unavailable optional input is represented as unverified.
Exact source reconciliation checks run against live read-only inputs and
do not depend on those reports.

Participation warnings count VTDs with ballots above registration. Contest
warnings count contest/VTD comparisons with votes above linked ballots.
County/state counts are aggregated from the appropriate VTD scope.
Historical records expose the two input warning counts separately.
Geographic repairs are visible in the VTD geography profile and demographic
label warnings in demographic context. These do not contribute to
participation or contest warning counts. Flag details are a separate
one-to-many relation; aggregate them before joining to numeric metrics.

Failed downloads remain visible in the import manifest and resource
coverage. Official totals and derived TLC totals remain distinct, with a
signed TLC-minus-official difference and source provenance. No value is
adjusted to close a discrepancy.

Structural validation checks source fact equality, key uniqueness,
coverage, weighted totals, denominator rules and decomposition. Known
source warnings do not fail publication. Strict validation also verifies
the recorded Parquet checksums.
