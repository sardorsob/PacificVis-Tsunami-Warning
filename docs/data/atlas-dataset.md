# Pacific tsunami atlas · Local dataset v1

Use this snapshot to inspect historical reports and find station coverage.
It is **for local descriptive work only**. It is not a public release, a
validation of physical arrival, or a source of warning lead times.

The 49 listed events span June 1996 to January 2018. This is the selection
in the atlas, not a complete earthquake or tsunami catalog. An event can
appear because it has a station record or a report the map can draw:
a resolved place and a reported time in [0, 1800) minutes.
A missing report, station or layer does not mean no tsunami occurred.

## Open the tables

The four CSVs are UTF-8 with headers. Read IDs as strings, not numbers.
An empty field is null; zero is a value. The literal `unknown` is retained
where supplied. JSON-valued cells contain one JSON array or object.
Times ending in Z are UTC. Geographic coordinates are separate latitude
and longitude columns in degrees, not the projected metres used on the map.
Keep longitude signs across the antimeridian; do not infer a common datum.

| File | Key | Rows | What one row represents |
| --- | --- | ---: | --- |
| events.csv | event_id | 49 | One reviewed earthquake origin in the atlas |
| reports.csv | event_id + report_id | 1,911 | One listed source row, including estimates without a reported time |
| places.csv | event_id + site_id | 1,531 | One resolved location used in that event |
| stations.csv | event_id + station_id | 261 | One station entry for that event, not necessarily a unique instrument |
| coverage.json | event_id + station_id | 261 | The corresponding station's coverage, in its native schema |

Start with reports. Left join places on `event_id` and `site_id` so the 377 rows
without a resolved site survive. To look for a station, join the place's
`record_station_id` to `station_id` within the same event. Keep
`record_link`: 111 places match a provider ID (`same_provider_id`), 167 are
nearby (`within_1km`) and 1,253 have no record link. Proximity does not
establish instrument identity. A station can exist without a linked report.

## Earthquakes and locations

In events, `label` is the display name, not an ID. `origin_time_utc`,
`latitude`, `longitude`, `magnitude` and `magnitude_type` describe the
reviewed USGS origin. Keep each magnitude scale. The atlas treats the
epicentre coordinates as longitude/latitude (EPSG:4326) for projection.

`has_arrivals`, `has_records` and `has_layers` indicate indexed files:
49 events with timing tables, 14 with station records, eight with published
contours. The last flag does **not** indicate whether any animation plays.
`stations` counts station entries. `ntwc_reported` and `ncei_reported` count
reported times, not estimates alone. `ntwc_pairs` counts exact same-row
pairs; `ntwc_pairs_with_position` additionally requires a place.
`reported_per_hour` contains two arrays by source, each with 30 counts
for hours 0 through 29. These count elapsed times in [0, 1800) minutes,
not all rows or only locatable map marks.

In places, `label` is the first linked source name; `position_status`
distinguishes reviewed and source positions. Their datum is unknown.
`distance_km` is geodesic distance from the epicentre on the WGS84
ellipsoid, rounded to 0.1 km. It is not an ocean route.

## Two clocks, not two measurements of the same thing

`source` distinguishes NOAA National Tsunami Warning Center (NTWC) and
NOAA National Centers for Environmental Information / World Data Service
(NCEI/WDS) reports. `source_id` and `source_sha256` identify the source
snapshot. `place_text` is the provider's place label; `gauge_kind` is
unknown for NTWC. Preserve the JSON `source_flags` even when empty.

- **NTWC (690 rows):** `reported_minutes` and `estimate_minutes` are
  relative to the reviewed USGS origin, not necessarily the origin used
  to make the estimate. `reported_origin` is `usgs_reviewed` when a
  reported time exists. The corresponding `_utc` and `_text` columns
  preserve exact times and normalized source text where available.
  There are 383 paired rows, 185 report-only rows and 122 estimate-only
  rows. `reported_minus_estimate_minutes` is positive for a later report;
  14 values are exactly zero. Use only the supplied differences.
- **NCEI (1,221 rows):** `reported_minutes` is the native duration
  (`reported_origin=ncei_native`). `origin_offset_seconds` is the NCEI
  origin minus the reviewed USGS origin when known. No date or estimate
  is inferred; do not shift durations or subtract times across providers.

Two reported times precede the origin and one falls beyond the 30-hour
display. Those values remain in the table. Neither an off-clock value nor
a same-row difference establishes which source is wrong. Reports may
share upstream evidence; do not count them as independent instruments.

## Station support

Station metadata gives the name, ID, coordinates, units, vertical reference
and number of rows in the source trace. Read the `products` array for
schema 1 and the single `product` for schema 2. The `sources` array retains
source IDs and SHA-256 digests sorted by ID. There are 22 multi-source
station entries. Do not treat their first source as the only contributor.
Depth in metres of water column and coastal water level
in metres are different quantities. The catalog does not contain the
647,338 underlying station rows, nor wave animations or model results.

Read `coverage.json` as a list, keyed like stations. Use
`records_schema_version` to choose the interpretation. All intervals
include the start and exclude the end.

- **1 · Tōhoku (10):** `support` describes five comparison windows plus
  `source_full`, whose bounds vary by station. `coverage_spans` and
  `gap_blocks` distinguish source blanks and absent coastal timestamps.
  Exact-grid coverage is not sample density. DART uses actual timestamps:
  strict coverage is inapplicable, not zero or evidence of a complete record.
- **2 · Other events (251):** `window` runs from six hours before to 30 hours
  after origin. `coverage_fraction` and `longest_supported_minutes` describe
  the selected product under `coverage_rule_id`, not the full archive.
  Never pool these fractions with Tōhoku's window-specific percentages.

## Provenance and limitations

The dataset version is `story-dataset-v1`. Its input is the internal schema-2
event index, basemap, layer manifests, timing and station files it pins.
With the reviewed files in `app/demo-public/data/`, run
`uv run --no-sync python -m scripts.story.build_dataset` from the repository
root. The builder requires an existing `data/processed/` parent, refuses to
replace `data/processed/story-dataset-v1/` and makes no network requests.

Source credits include
USGS, NOAA NTWC, NCEI/WDS, NOAA CO-OPS and DART, the IOC sea-level service
and its station providers, and preserved archive captures. Use the project's
source ledgers and original provider terms for attribution. A checksum
establishes byte identity, not permission to redistribute.

`manifest.json` records the version, restrictions, table counts and file
sizes and SHA-256 digests. Input names refer to the source bundle, not files
included here. Outputs include this dictionary; the manifest cannot hash
itself. Seven timing files refer to an earlier checksum for the same station
manifest. `historical_records_fingerprints` lists each event, path, historical
digest and current digest. Rechecking the provider-ID and distance rules
against current stations reproduces all 1,531 place-link decisions. This
does not establish that historical and current traces are identical.

A future change in inputs or interpretation needs a separately
reviewed version. Do not publish this directory or copy it into a web root.
