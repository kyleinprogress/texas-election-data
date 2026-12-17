# Metric definitions

The [metric inventory](../../reports/analytics/metric-inventory.csv) contains
the 29 versioned definitions. The publication includes both
`analytics.analytics.dim_metric` and `metric-registry.json`. Python consumers
can use `txelections.analytical_metrics.registry()`.

Raw counts are preserved. Aggregate counts at the requested level before
dividing. A null count makes its aggregate null. A reported zero remains
zero. Zero denominators yield null. Ratios are fractions, relative change
is percent, and a difference of rates multiplied by 100 is percentage
points. Presentation precision belongs in the registry, not the facts.

Single-selection ballot gaps and participation rates require reviewed rules
and complete coverage. They may expose negative gaps and ratios over one.
Party output sums reviewed candidate mappings only. Unmapped candidates
still contribute to the contest denominator. The margin is Republican
minus Democratic share of combined votes, expressed in percentage points.

The symmetric decomposition uses changes in registration times mean turnout
and changes in turnout times mean registration. Each term is calculated
directly at the requested geographic level. The result describes the
observed difference mathematically. County components need not equal
summed VTD components. Validation tolerates a residual up to 0.000001 ballot.

Demographic context uses a fixed April 1, 2020 baseline on 2024 VTDs.
VAP-based ratios are per resident, with no claim about eligibility.
The TLC categories can overlap. Spanish surname turnout is preserved in
the source facts and excluded from metrics.

Add a formula in `analytics.sql`, register the definition in
`analytical_metrics.py`, and add a fixture for the metric's denominator,
null behavior and level of aggregation.
