# Pacific tsunami atlas · Local dataset v2

Use this snapshot to find an earthquake, inspect what each source reported
and check whether a station file exists. All 106 earthquake IDs match the
[public explorer](https://tsunami-propagation-explorer.vercel.app/events/).
The research tables stay local. They cannot establish physical onset, wave
height at an unsampled location, or time available to evacuate.

## What the counts mean

| File | Original | Extension | Total | Key within an event |
| --- | ---: | ---: | ---: | --- |
| events.csv | 49 | 57 | 106 | event_id |
| reports.csv | 1,911 | 1,683 | 3,594 | report_id |
| places.csv | 1,531 | 1,681 | 3,212 | site_id |
| stations.csv | 261 | 86 | 347 | station_id |
| coverage.json | 261 | 86 | 347 | station_id |

Keep IDs as strings. Join each child table on `event_id` plus the indicated
key. Use a left join from reports to places to keep unlocated reports.
Rows count source records and location entries. Several can describe the
same site or instrument. Empty CSV fields are null. Zero is a value.
The JSON columns preserve lists and nested source metadata.

**The two cohorts have different selection rules.** Do not use their counts
to infer a trend in tsunami occurrence, measurement coverage or travel time.

- `original` covers June 1996 through January 2018. The
  [v1 dictionary](atlas-dataset.md) defines the original event selection,
  NTWC pairs, NCEI gauge durations, reviewed positions and native station
  schemas. V2 keeps those rows in their original order with all existing
  values. The separate v1 package and its manifest remain unchanged.
- `extension` covers 2019 through 24 October 2026. The
  [selection and source checks](modern-events.md) use a 25 December 2026 UTC
  snapshot of NOAA NCEI/WDS and reviewed USGS origins. These events include
  field surveys and reports without timing. V2 keeps every source report
  for the selected events. It makes no claim of complete coverage for 2026.

## Find an event

Use `event_id` for the reviewed USGS earthquake. Check `origin_time_utc`,
especially for nearby earthquakes with the same label. The origin uses
geographic latitude and longitude in degrees and retains the reported
magnitude scale. `noaa_event_id` holds the extension crosswalk. The
`map_family` and `map_modes` fields describe the public comparisons.
They do not indicate a reported arrival, station record or published contour.

`report_count` counts all reports. `stations` counts available inventory
entries. The original research file flags `has_arrivals`, `has_records` and
`has_layers` are null for the extension. No NTWC collection was assessed
for this cohort. Its NTWC counts and hourly series are null, even though
a filter for NTWC returns an empty page.

## Read a report

For the 57 newer events, `source` is `ncei`. `source_id` names the response
page and `source_sha256` identifies its exact bytes. `report_id` prefixes
the native ID with `ncei:`. Five doubtful rows carry `doubtful` in
`source_flags`. The additional JSON field `ncei_fields` is null for v1 rows.

| Extension field | How to read it |
| --- | --- |
| travel | Native travHours and travMins. Only 217 complete positive durations from 12 events populate reported_minutes and ncei_reported. Six partial durations remain partial. |
| arrival | Source day, hour and minute for arrival. 562 complete triples, 29 partial. |
| maximum | Separate maximum-wave day, hour and minute. 902 complete triples, four partial. |
| measurement_type_id | Native code. Codes 2 and 3 identify tide and deep-ocean gauges. Other codes retain their number and use other_or_unknown. |
| coordinates | Source position status. Two rows lack coordinates and have no site_id. |

The clock fields can overlap on the same row. No month, year or UTC arrival
is inferred from them. `reported_origin=ncei_native` identifies a supplied
duration. `origin_offset_seconds` is the NCEI origin minus the reviewed USGS
origin. Do not use it to shift the reported duration. The NCEI series in
`reported_per_hour` counts supplied durations in the first 30 hours.
No new estimate, paired difference or validated arrival is derived.

Each positioned extension report retains a separate place keyed by its
report ID. Coordinates describe reported effects, with unknown accuracy,
datum and CRS. Longitude signs are retained. `distance_km` is geodesic
distance from the epicentre on the WGS84 ellipsoid rounded to 0.1 km.
No station link is inferred from proximity or matching names.

## Check station coverage

Fifteen events have station entries. Only the Kamchatka event
`us6000qw60` adds new station files. The `kamchatka-2025` schema covers
26 DART and 60 coastal files. Use an ID such as `21419` as a string.
`sources` identifies the file, URL and digest. No samples are copied.
Station position, vertical reference and coastal units remain unresolved.
A zero count for another event means no file here.

In coverage, start and end preserve the source calendar without a UTC
suffix. The time basis and provider flags require further review.
`samples` counts file rows, `flagged_9999` counts rows with a sentinel in
any of three measurement fields, and `repeated` counts adjacent repeated
timestamps. Across 591,913 samples there are 3,949 flagged rows and 360
repeated steps. `max_step_s` describes the largest calendar step.
Do not align these series with a clock or use them for arrival validation.

## Reproduce and verify

Use Python 3.12 or 3.13 with the project's locked development environment.
Start with the verified [v1 snapshot](atlas-dataset.md#provenance-and-limitations)
and the matching [extension inputs](modern-events.md#reproduce-the-extension)
under `data/raw/extension-v1/`. From the repository root run

```sh
uv run --no-sync python -m scripts.story.build_dataset_v2
uv run --no-sync python -m scripts.story.query_dataset describe
```

The builder reads local files only and refuses to replace an existing
`data/processed/story-dataset-v2/`. The manifest links to the original
manifest and lists the reviewed catalogs, response pages, station files,
inventories, map index and output digests. Keep v1 for its full source
chain and historical manifest changes. Revisions require a new review.

Credit USGS ComCat, NOAA NCEI/WDS, NTWC, DART, CO-OPS and the original
providers identified in the [source ledger](../data-sources.md). Preserve
provider terms and original attribution. Public redistribution and
arrival comparisons remain withheld. Use a trusted offline client and
model. Never send the tables or returned rows to hosted services.
