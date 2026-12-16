# Texas Election Data
Local, reproducible ingestion of Texas Legislative Council VTD election results. Licensed source data: Creative Commons Attribution, Texas Legislative Council. This is an independent starter project, not an official election results service.

## Quick start
Install uv (https://docs.astral.sh/uv/), then:

```sh
uv sync
uv run txelections discover 2024_general
uv run txelections sync 2024_general
uv run txelections sync 2022_general 2024_general
uv run pytest
```

`discover` lists every CKAN resource, including district races, without hardcoding race IDs. `download` caches raw payloads by resource ID, plus metadata and SHA-256 manifest. `build` rebuilds DuckDB and Parquet from cached files. `sync` does both; `--refresh` re-fetches cached payloads. Run from repo root. Override the data directory with `--data-dir PATH` before the subcommand. A build replaces the previous database with the selected packages, not an incremental append.

## Sources and geography
- https://data.capitol.texas.gov/dataset/2024_general
- https://data.capitol.texas.gov/dataset/2022_general
- https://data.capitol.texas.gov/topic/about/elections
- https://data.capitol.texas.gov/dataset/vtds
- https://data.capitol.texas.gov/dataset/comprehensive-election-datasets-compressed-format

The portal describes its current election directory as 2024 general VTD geography, which is the default vintage for the two configured packages. Verify metadata before combining other vintages. The 2026 dataset is expected February 2027 per TLC; discover its actual package slug when published. Use `--vintage` only when all selected packages share that verified geography. The API URLs for the 2024 voter and Senate resources are respectively https://ted.capitol.texas.gov/api/Offices/510/1428/vtd and https://ted.capitol.texas.gov/api/Offices/510/2/vtd. The downloader discovers these automatically from CKAN metadata.

## Outputs
`data/raw/<package>/package.json`, `manifest.json`, and immutable-by-default `.raw` payloads; `data/processed/elections.duckdb`, `turnout.parquet`, `results.parquet`, `build_issues.json`. Results are long format, preserving original candidate column, contest title, source resource ID, election code and geography vintage. Null counts remain null. Candidate codes are provisional, not a validated party lookup; W is a write-in flag. Spanish surname turnout remains raw until documented. County code is the first three characters of CNTYVTD; verify against boundary metadata.

Query without installing a separate CLI:
```sh
uv run python -c "import duckdb; print(duckdb.connect('data/processed/elections.duckdb', read_only=True).sql('select * from county_turnout limit 10'))"
```
See `sql/examples.sql` for more queries. For geographic analysis, obtain the matching VTD shapefile and join on VTDKEY within vintage. GIS ingestion is not implemented yet.

## Validation and limitations
The source listing and example endpoint URLs were verified against the portal, but direct network requests to CKAN/TED could not be tested in the authoring environment. The actual TED response format is unverified; the parser supports flat CSV, JSON record arrays and common JSON wrappers. Unknown formats or column names fail visibly rather than silently dropping records. Inspect `build_issues.json` and add fixtures/adapters for any unexpected resources. The sample tests use supplied data, not live data. Full database integration requires installing DuckDB. Historical VTD values may be geographically allocated and differ from official returns. Reconcile sums against official SOS/county results before publication. Missing candidate counts are not zero. The pipeline does not yet ingest bulk historical ZIPs, shapefiles or population data. No individual voter data is collected.
