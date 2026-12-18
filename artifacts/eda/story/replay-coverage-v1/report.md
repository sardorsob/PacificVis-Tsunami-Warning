# What can the map replay without contours?

All **41 of 49 development events without a published contour layer** have at
least one reported-time point the map can animate. Only six of the 41 have
station traces. A point lights at the assigned time; it does not show how the
wave traveled between stations. No newly verified numerical wavefront or
release change resulted from this audit.

| Mark group | Events with marks | In-window marks | Distinct positions | Distinct times | Distinct position–time pairs |
|---|---:|---:|---:|---:|---:|
| NTWC reported times | 14 | 108 | 108 | 106 | 108 |
| NTWC published estimates | 13 | 92 | 92 | 90 | 92 |
| NCEI durations, unflagged | 39 | 444 | 443 | 414 | 443 |
| NCEI durations, doubtful | 0 | 0 | 0 | 0 | 0 |

Each count covers marks with a served place and elapsed time in **[0, 30 h)**.
Distinct positions use exact projected map coordinates; distinct times use the
served minute values. Distinct counts are calculated within each event and
mark group, then summed across events. The same site may recur across events,
sources or flags. Twelve events have both NTWC reported and NCEI marks.
These groups are not independent and should not be added as a census of
stations or detections. An unflagged NCEI value is not a verified onset; zero
doubtful marks describes the served replay, not the full NCEI archive. NTWC
estimates are separate from NTWC reports, and the NTWC and NCEI reported
clocks keep their different source origins.

Excluding estimates, 34 events have at least two distinct positioned report
times **within a single mark group**; the other seven have only one per
nonempty group. NTWC reports alone have two or more distinct times in 12
events and exactly one in two events. Unflagged NCEI durations have two or
more in 31 events and exactly one in eight. The 34-event count uses the
stronger single group for each event, without merging the source clocks.

## Three contrasting starting points

| Event | NTWC reported positions | NCEI unflagged positions | Station traces | Research next step |
|---|---:|---:|---:|---|
| Chiniak (2018) | 0 | 26 | 0 | Check [PMEL event material](https://nctr.pmel.noaa.gov/alaska20180123/) for original timed geometry and consider a separate offshore capture review. Zero NTWC map points does not mean zero listed NTWC reports. |
| Sulangan (2012) | 6 | 17 | 0 | Use the NTWC JPEG to identify the original product, not to derive a front. There is no reviewed PMEL date lead in the pinned screen. |
| Haida Gwaii (2012) | 50 | 92 | 38 | Highest priority for asking about an original time field. The [Haida source check](../coverage-expansion-v1/haida.md) found image products, not numerical geometry. The ETOPO2v2c source cell was dry; do not move the source offshore to force a paired calculation. |

## What to recover next

- **Published geometry:** The archived source screens contain 24 NTWC JPEG
  candidates and 18 PMEL date leads. Neither establishes native geometry.
  Recheck event/component and origin, CRS, time units and reference, model
  version and reuse terms with any original timed linework or time grid.
  Resolve compound origins and conflicting dates before assigning a product.
- **Fresh inventory check (16 December 2026):** A read-only request to the
  [NCEI ArcGIS JSON inventory](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer?f=json)
  returned HTTP 200. The [layer IDs and titles](inventory.csv) preserve the
  date screen: parse each title's first word as year/month/day and compare
  with each event's UTC origin date, allowing one day either side.
  It lists 21 polyline layers, with EPSG:4326 service metadata
  and Query support advertising JSON, GeoJSON and PBF. None of the 21 titles
  has a catalog date within one UTC calendar day of the 41 origins. The
  inventory body SHA-256 was
  `308953158f3c6792c80a533ff5388bbc67c1c25afc2165dde4abbec08ca007d7`.
  This refresh supersedes the access failure in the
  [frozen archive screen](../pacific-coverage-v1/archives.md). No features
  were requested because the date screen found no candidates. This is a
  check of the service's titled layers, not a claim about other archives.
- **Independent calculations:** The pinned [GEBCO/ETOPO2v2c comparison](../pacific-coverage-v1/models.md)
  has 33 paired calculations, four dry-source exclusions and four unresolved
  sequence holds. Chiniak and Sulangan paired mean absolute differences on
  common finite probes are 7.44 and 8.91 minutes, respectively. These are
  grid/model differences, not errors against observed arrivals or independent
  confirmations. The calculations and all recovery leads remain research only.

## Reproduce

The [event census](events.csv) verifies the local served `events.json` against
its pinned SHA-256, then each report's byte count and SHA-256 against that
index before reading it. The audited index SHA-256 was
`6518cc592c1bf865fef552d3daed623848f67d3ab63aa73fd51b7ecae63c11cc`.
The script also verifies the three pinned research CSV hashes and checks event
identity before joining. It reads no raw observations and makes no network
requests.

```sh
python -m scripts.story.audit_replay_coverage \
  --served-data /path/to/atlas/app/demo-public/data \
  --output /tmp/replay-coverage-recheck.csv
```

Use the project's existing Python environment and a new output path. This is
a descriptive audit of the historical atlas, not a forecast or warning tool.
