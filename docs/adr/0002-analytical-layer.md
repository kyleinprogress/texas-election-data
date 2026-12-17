# ADR 0002: Portable analytical snapshots

**Accepted for the proposed v0.4.0 baseline.**

Read the existing election, spatial and demographic DuckDB files through
read-only attachments. Copy relevant tables into a staging analytical
database, verify record multisets with `EXCEPT ALL` in both directions,
and publish the built database only after structural validation. The output
uses local facts, dimensions, rollups and views. It has no live dependency on
the original absolute filesystem paths. The source databases remain the
systems of record.

Store geography once by vintage and identifier. Reference the existing
GeoParquet files for geometry. Materialize reusable participation, contest and
candidate rollups at VTD, county and state levels. Keep comparative and
demographic context views over those results. Geographic joins use the
verified VTD identifier and county FIPS. Each geographic ratio divides
compatible aggregated counts. Preserve missing values, negative ballot gaps
and source coverage. Keep official references separate and record their URLs
and retrieval dates.

Use the package identifier for elections, package plus resource ID for a
contest, and contest plus exact source column for a candidate option. Only
reviewed exact resource pairs support contest comparisons. Participation
pairs require known election dates and common geography. Same-cycle and
adjacent general pairs are defaults. Other eligible pairs are available as
descriptive comparisons. Quality findings remain queryable and only scoped
counts propagate into metrics.

Use versioned Parquet contracts for fast local reads. Retain DuckDB for
offline ad hoc analysis. The frontend can look up metric and catalog metadata
and join map records to geometry without reconstructing formulas. A future
application can benchmark static Parquet delivery and lightweight query
endpoints using the same contracts before choosing deployment architecture.
