# ADR 0001: Use published TLC counts on 2024 VTDs

**Accepted for the proposed v0.3.0 baseline.**

Use TLC's published 2020 Census counts on its 2024 primary and general VTD
geography. Join on vintage and VTDKEY and independently check county FIPS
and source TLC CNTYVTD against the verified boundary identifiers. TLC's source
CNTYVTD embeds an internal county key. Preserve it separately from the
county FIPS plus VTD representation used for the election join.

Reconcile statewide and county sums against the 2020 Texas PL 94-171
summary file, using state and county records directly. Retain PL-only
housing and race categories at their original geography. The Census
summary file is authoritative for the original county and state totals.
Retain TLC and Census records with their distinct provenance.

The catalog includes plan-specific block equivalencies, but we did not
verify a block assignment to this VTD vintage. Since TLC already publishes
aligned counts, no custom allocation is needed. Block cardinality, splits,
weights and unmatched block population cannot be assessed from aggregates.
Treat that lineage as unverified. Preserve published zeros distinctly from
missing VTDs and keep overlapping TLC categories distinct.

Keep ACS and CVAP at their published resolution when added. A crosswalk or
allocation method for additive estimates would require a separate decision
and uncertainty analysis. Keep demographic data and source archives
separate from election facts and geometry.

Eight TLC display labels look like spreadsheet date conversions. Preserve
the source label and use the verified boundary label only where VTDKEY,
county FIPS, and source TLC CNTYVTD all agree. Record each difference in the
audit and DuckDB quality flags.
