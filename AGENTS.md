# Project instructions
Build a reproducible, nonpartisan Texas election data pipeline. Use uv and Python 3.11+. Work on feature branches; do not commit raw data or databases. Preserve source files and checksums. Never silently discard unrecognized resources, columns, nulls or duplicate keys. Keep election date separate from geography vintage; validate vintage from TLC documentation before joining. Candidate codes are provisional; W means write-in, not party. Do not infer ethnicity or individual votes. Validate against official totals and document allocations and discrepancies. Add fixture tests for new formats. Run `uv run pytest` before committing. Prefer DuckDB SQL for aggregations; add GeoParquet support later. Do not assume 2026 resources are available or use 2024 geography for them without verification.

For Census ingestion, preserve original GEOIDs as text, source variable IDs,
statistical universes, observation periods, geography vintages, and
measurement types. Verify authoritative relationships before allocation.
Retain published estimates and margins of error at their source geography
unless a defensible transfer is documented. Preserve zero counts and
missing or suppressed values distinctly. Never infer CVAP from VAP or
individual voting behavior from aggregate demographics.

Build analytics from read-only published source databases. Use exact
election/resource/column identities for reviewed metadata and comparison
overrides. Aggregate counts before computing ratios. Scope quality flags
to the affected metric or source, retain unknown metadata, and keep
official references distinct from TLC-derived totals. Keep geometry in its
published layer and carry demographic observation dates into all context.
