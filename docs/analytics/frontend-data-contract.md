# Frontend data contract

Read the manifest for filenames, checksums and schemas. Exports use
ZSTD-compressed Parquet, deterministic sort keys and
`metric_definition_version`. The data dictionary defines the natural keys.
Null is meaningful and should be preserved in transport and presentation.

For a turnout map, select `metric_id`, election or comparison, and geography
level from `map-turnout-metrics.parquet`. Records carry vintage, geographic
identifier, metric value, unit, baseline and comparison values where
applicable, coverage and quality status. For turnout change, baseline and
comparison values are turnout fractions and the displayed metric is
percentage points. Join VTD records to the existing GeoParquet by vintage
and VTDKEY, county records by vintage and five-digit FIPS. The statewide
identifier is `48`. No geometry is copied into analytical exports.

For candidate maps, query the appropriate contest export by contest and
candidate IDs. Party results and contest comparison data have separate
exports and expose verified parties, denominators and eligibility.
Treat missing geography/contest pairs as absent or unverified unless
separate jurisdiction evidence supports a stronger classification.

Use the metric registry for units, descriptions and presentation precision.
Use coverage indicators and scoped quality counts in tooltips. A chart
comparing elections should display the cycle relationship and the April
2020 demographic observation date if population context is shown.
