# 2024 Texas boundary audit

The geography build contains 9,712 TLC VTDs and 254 Census TIGER/Line
counties. A DuckDB Spatial join on vintage and VTDKEY matched all 38,848
published turnout rows across the four elections.

| Check | Observed |
|---|---:|
| Missing, empty, or nonpolygonal source features | 0 |
| TLC VTD source ring self-intersections | 5 |
| Invalid analytical or visualization derivative features | 0 |
| VTD overlap pairs above 1 m² | 0 |
| County overlap pairs above 1 m² | 0 |
| VTDs extending more than 1 m² beyond their assigned Census county | 289 |
| Candidate internal county coverage gaps above 1 m² | 7 |

The repaired VTD keys are 3164, 6505, 7662, 8827, and 9331. Original
geometries remain in the source export. Repairs apply to derivative geometry
only. TLC source CRS is NAD83 Lambert Conformal Conic. The Census county
source CRS is NAD83. Derivatives use EPSG:5070 and EPSG:4326.

Every county has some area difference above the reporting threshold.
The largest VTD protrusion is about 0.554 km² in Cameron County (VTDKEY
1429). Cameron also has the largest county area outside its assigned VTD
union, about 9.80 km². These checks compare two independent boundary products.
Review the largest mismatches against source geography before treating them
as true coverage gaps or assigning features by spatial containment. Use the
published county identifier for election reporting.

The audit status is **WARN** and strict validation returns 1. Full-resolution
and derived geometries are available locally for inspection. The VTD web
export is about 72 MB at full resolution and 9.5 MB simplified. VTD
simplification preserves individual polygon topology. County simplification
preserves shared coverage edges.

Sources: [TLC 2024 VTD shapefile](https://data.capitol.texas.gov/dataset/vtds/resource/906f47e4-4e39-4156-b1bd-4969be0b2780),
[2024 TIGER/Line counties](https://www.census.gov/cgi-bin/geo/shapefiles/index.php?layergroup=Counties+%28and+equivalent%29&year=2024).
The detailed audit, checksums and exports are in `data/processed/geography/`.
