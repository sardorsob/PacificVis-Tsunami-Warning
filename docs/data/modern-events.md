# Pacific earthquake maps from 2019 through 2026

[Browse the earthquakes](https://tsunami-propagation-explorer.vercel.app/events/)
or open [Kamchatka on 29 July 2025](https://tsunami-propagation-explorer.vercel.app/events/2025-07-29-kamchatka-peninsula-russia-232452/).
The public explorer adds 57 earthquakes to the original 49. The latest
selected event occurred near Port-Olry, Vanuatu, on 24 October 2026.
The [v2 research dataset](atlas-dataset-v2.md) and local MCP server include
both cohorts. The [original v1 snapshot](atlas-dataset.md) remains available
for the first 49. The two selections use different inclusion criteria.
Counting earthquakes across them would give a misleading picture of trends.

## How the events were selected

On 25 December 2026 UTC, we checked 154 entries returned by the
[NOAA NCEI/WDS Global Historical Tsunami Database](https://doi.org/10.7289/V5PN93H7)
for 2019–2026. We selected Pacific region codes 81–89, earthquake cause
code 1, definite tsunami validity code 4 and source magnitude at least 6.5.
This excludes doubtful cases and volcanic sources such as the January
2022 Tonga eruption. The selection is a snapshot. Agencies can add or
revise records.

Each of the 57 selections matched exactly one reviewed earthquake in
[USGS ComCat](https://earthquake.usgs.gov/data/comcat/) with magnitude
at least 6.5 and USGS location source. We required origins within ten
seconds and 50 km, and magnitudes within 0.3. We used the USGS catalog
solution for Chignik and Cape Mendocino, where the preferred network
solutions differed. The map uses the USGS origin in UTC and geographic
longitude and latitude in degrees. Labels describe the region near the
epicenter. A town in a label is not a tsunami observation site.

| Year | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Selected earthquakes | 2 | 6 | 8 | 8 | 9 | 6 | 12 | 6 |

## What moves on the map

For 51 events the animation advances a calculated travel front in
ten-minute steps. A periodic spherical fast marching calculation starts at
the cell containing the earthquake. Its local speed depends on water depth.
This simplified source omits fault extent, rupture duration, landslides
and other shocks. It cannot predict wave height, coastal inundation,
an observed arrival or the time available to respond.

Fifty earthquakes support five comparisons each. The first compares
ETOPO2v2c at 2′ with GEBCO 2025 at 6′. The others change ETOPO resolution,
shift the seed one ETOPO cell north, compare products at 6′ and compare
products at 2′. At Atiquipa, Peru, only the first and last pairs pass.
The northern cell is dry and the larger ETOPO blocks lack full water coverage.

Six locations have depth maps only. At Santa María Xadani, Acapulco,
Bantay, Aguililla, Hualien and San Marcos, at least one starting grid
lacks a wet cell. We left those origins in place. Each regional map
shows depth in meters, positive downward, on cells wet in both products.
The common vertical datum is unknown.

The 252 travel pairs follow the [original display contract](railway-atlas.md#input-and-display-contract).
We check Pacific connectivity independently of travel time, including
the longitude seam. We withhold coastal, disconnected and unsupported
pixels, estimates beyond 30 hours and differences above one hour for
the selected pair or the baseline check. Each map samples the Equal Earth
display at 40 km spacing. Angles in grid labels describe the input spacing.
Zooming does not recover finer detail.

## Historical evidence and quality checks

The [report inventory](../../artifacts/eda/story/modern-v1/reports.jsonl)
matches 1,683 distinct NOAA report IDs across 61 pages. Of these rows,
562 include day, hour and minute for arrival and 902 include all three
fields for the maximum wave. The groups overlap. Five rows carry a
doubtful flag and two lack coordinates. We kept the flags and missing
values. An event page links to NOAA and gives the number of reports,
including field surveys. We did not convert those counts to station counts
or assign arrival times from the maximum wave.

For Kamchatka we also checked the [NOAA station summary](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/recent-significant-events/kamchatka-jul-2025-tsunami-dart-summary)
against the [file directory](https://www.ngdc.noaa.gov/hazard/data/DART/20250729_kamchatka/).
The directory supplies the text file for DART 21419 where the summary
links to an image. The [86 file checks](../../artifacts/eda/story/modern-v1/stations.jsonl)
cover 26 DART and 60 coastal series, with 591,913 rows. We flagged
3,949 rows containing 9999 in the measurement, tide or residual and
360 repeated timestamp steps. We compared calendar fields with the day
of year and checked the residual against observation minus fitted tide
to within 0.00016 m on unflagged rows. Station timestamps retain the
source calendar fields. The time basis, datum, provider flags and rights
need individual review before any station playback. Raw series, NOAA
report rows and provider animations stay out of the public package.

## Reproduce the extension

Use the project Python environment. The [source queries and checksums](../../scripts/story/modern_catalog.py)
refer to a specific snapshot. Live responses can change. A changed checksum
requires review before reuse. For the local v2 tables, only the first three source checks below are
needed alongside the frozen v1 package. Those commands can request
missing inputs from the providers. The v2 builder itself stays offline.
The grid runs also require the original
[local ETOPO and GEBCO inputs](regional-reuse.md) and the
[pinned 2′ tiles](../../artifacts/eda/story/fine-relief-v1/tiles.json).
Start with an empty data/interim/extension-v1 directory. Each full grid
run needs several GB of memory. Run them in sequence on a small machine.

```sh
python -m scripts.story.modern_catalog
python -m scripts.story.modern_reports
python -m scripts.story.modern_stations
for grid in native north gebco fine scale
do
    python -m scripts.story.modern_fields "$grid"
done
python -m scripts.story.modern_fields coastal us6000n8tq
python -m scripts.story.modern_maps
cmp data/interim/extension-v1/screened.json app/atlas/screened.json
npm run check
```

The station audit is independent of the map build. The [field inventory](../../artifacts/eda/story/modern-v1/fields.jsonl)
includes rejected cells. Add `--audit` to each field command to recheck
the seed and calculate the saved sample digest. The exporter checks these
digests and the original 49-event manifest, then writes the new maps to
`data/interim/extension-v1/maps`. The public build verifies the committed
files without access to raw observations or model caches.
