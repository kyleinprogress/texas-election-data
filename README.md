# Texas Election Data
Local, reproducible ingestion of Texas Legislative Council VTD election results. Licensed source data: Creative Commons Attribution, Texas Legislative Council. This is an independent starter project, not an official election results service.

## Quick start
Install uv (https://docs.astral.sh/uv/), then:

```sh
uv sync
uv run txelections discover 2024_general
uv run txelections sync 2024_general
uv run txelections sync 2024_general --delay 3
uv run txelections sync 2022_general 2024_general
uv run pytest
```

`discover` lists every CKAN resource, including district races, without hardcoding race IDs. `download` caches raw payloads by resource ID, plus metadata and SHA-256 manifest. `build` rebuilds DuckDB and Parquet from cached files. `sync` does both; `--refresh` re-fetches cached payloads. Run from repo root. Override the data directory with `--data-dir PATH` before the subcommand. A build replaces the previous database with the selected packages, not an incremental append.

By default, failed downloads stop `sync` before the build, and `build` rejects incomplete manifests. To build available data when some source downloads fail:

```sh
uv run txelections sync 2024_general --delay 3 --allow-incomplete
# Build the existing cache without retrying downloads:
uv run txelections build 2024_general --allow-incomplete
```

Partial builds print warnings and record every missing resource and its download error in `data/processed/build_issues.json` and the DuckDB `build_issues` table (`SELECT * FROM build_issues`). These omissions also apply to the exported Parquet files, so retain the issues report with those exports. The flag permits missing downloads only; checksum, parsing, and duplicate-key errors still prevent publication. A later successful rebuild clears the missing-resource records. Partial builds replace the previous database and exports just like complete builds.

## Import status

Run `uv run txelections status` to compare cached downloads with the current
DuckDB build across elections. Pass an election package such as
`uv run txelections status 2024_general` to see individual failures.

New builds include an `import_manifest` table with resource IDs, source URLs,
import outcomes, normalized row counts, and checksums. Existing databases
report legacy coverage until rebuilt. Attempt counts are currently unknown.
Status reports import coverage. Required contest coverage and reconciliation
against official totals are separate from this report.

## Sources and geography

Downloads pause for one second before each resource request by default. Set `--delay SECONDS` on `download` or `sync` to change this (fractional seconds are supported; `0` disables the pause). Cached files do not incur a delay. Transient HTTP errors still use the existing retry backoff. After a failed run, rerun without `--refresh` to keep completed downloads and retry missing files. A delay can reduce request pressure, but cannot guarantee that the source server will stop returning 500 errors.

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
`CNTYVTD` is a text identifier. The parser preserves letter suffixes, internal letters, hyphens, and slashes in source VTD names (for example `4392827A`, `11341A1`, `10903-3`, and `17704/6`). It accepts a three-digit county prefix followed by a four- or five-character VTD name using ASCII letters, digits, hyphens, and slashes; legacy short numeric identifiers are zero-padded to seven characters. TLC documents suffixed VTDs for noncontiguous pieces of precincts in its [VTD documentation](https://data.capitol.texas.gov/dataset/vtds). Suffixes and punctuation are never stripped or merged. Fixture counts are synthetic.

The source listing and example endpoint URLs were verified against the portal, but direct network requests to CKAN/TED could not be tested in the authoring environment. The actual TED response format is unverified; the parser supports flat CSV, JSON record arrays and common JSON wrappers. Unknown formats or column names fail visibly rather than silently dropping records. Inspect `build_issues.json` and add fixtures/adapters for any unexpected resources. The sample tests use supplied data, not live data. Full database integration requires installing DuckDB. Historical VTD values may be geographically allocated and differ from official returns. Reconcile sums against official SOS/county results before publication. Missing candidate counts are not zero. The pipeline does not yet ingest bulk historical ZIPs, shapefiles or population data. No individual voter data is collected.

## Data quality audit

```sh
uv run txelections audit
uv run txelections audit 2020_general 2024_general
uv run txelections audit --reconcile --strict
```

The audit opens the current DuckDB database read-only and reads the download
manifests. It writes Markdown, versioned JSON and CSV reports to
`reports/audit/` by default. `--output PATH` selects a different report and
reference directory. Checks cover resource completeness, identifiers, duplicate
keys, counts, turnout, candidate metadata and within-vintage geography mappings.

Results use `PASS`, `INFO`, `WARN`, `FAIL`, `NOT_VERIFIED` and
`NOT_APPLICABLE`. Severity is independent of status. With `--strict`, critical
confirmed failures return exit code 1 after export. Missing databases and
requested elections also return 1. Warnings require investigation and can
reflect how TLC allocates historical returns, combines precincts or estimates
turnout. In an incomplete build, statewide coverage can coexist with missing
local contests. Classifications based on resource titles should be reviewed.

`--reconcile` uses reviewed SOS figures in
`reports/audit/references/official-totals.csv`. Each row includes election,
metric, official total, source URL and retrieval date. Statewide registration
and turnout use the SOS historical statistical series. Contest totals use
`contest:<resource_id>`, candidate totals use
`candidate:<resource_id>|<exact source_column>`, and county turnout and
registration use `county_ballots:<county code>` and
`county_registered:<county code>`. Cache the source separately and review the
mapping before adding figures. Unmapped comparisons remain `NOT_VERIFIED`.
Interpret turnout differences in light of source definitions and reporting
snapshots. Weighted turnout is total reported ballots divided by total
registration. Spanish surname turnout is excluded from derived metrics while
its source field unit remains unverified.

To add a record check, add a SQL predicate and severity to `findings` in
`src/txelections/audit.py` and exercise it with a synthetic fixture. Keep
identifier comparisons within vintage and use verified boundary files or
crosswalks for physical geography comparisons.

Use `uv run txelections audit --reconcile --strict --compare-raw` to also
compare every published resource with its cached TLC records. This checks the
published checksum and compares record multisets, preserving duplicate
multiplicity, candidate column names, geography identifiers, and null counts.
It reads one resource at a time and leaves the cache and database intact.
The reconciliation CSV includes the raw TLC total when the underlying records
match exactly. `turnout-flags.csv` identifies affected VTDs and contests, and
the outlier CSVs summarize magnitude, county concentration, and recurrence.
[Source discrepancy findings](reports/audit/source-discrepancies.md) document
the current four-election comparison.
