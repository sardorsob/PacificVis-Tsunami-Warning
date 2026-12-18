# Pacific animation coverage

The atlas has published hourly travel-time contours for **8 of 49** events.
For the other **41**, 33 modeled fields now play in a separate, local research
viewer. They are not additions to the published-contour count. No observed
wavefront, warning lead time or estimate of wave height follows from these maps.

## What the model viewer shows

The [IH-Tsusy database](https://nhess.copernicus.org/articles/26/2415/2026/)
provides earthquake scenarios. The [field inventory](native-grids.csv) records
the catalog and exact file URLs, hashes, sizes, coordinate checks and available
levels as checked on 2026-12-17. All 41 USGS IDs matched. We queried the local
calendar date because the catalog's zone-free clock agrees with Europe/Madrid
for these events. This is an empirical cross-check, not the simulation clock.

The provider listed 35 TTT paths. Both Shingū component files failed at their
API and [directory](https://ihthredds.ihcantabria.com/thredds/catalog/tsunamis/catalog.xml)
paths (404 and 400). Ishigaki, Big Lagoon, Fox Islands, Port-Vila, Lata and
Gisborne had no path. [JRC](https://webcritech.jrc.ec.europa.eu/TATNew_web/Calculations/List)
had calculation leads for the latter five but the checked product directories
returned 403. No neighboring shock or nearest scenario was substituted.

Each of the 33 files has a static longitude-by-latitude grid of 2,700 × 1,165
cells at 8 arcminutes. The preview samples the nearest native cell, with the
file's own longitude origin, at Equal Earth pixel centers (160° W, assumed
WGS84). Forward projection must recover the center to within one metre. Missing,
negative and nonfinite values stay blank of timing information. Values round
up to tenths; gold marks the latest half-unit and blue the lower levels.
The small-scale Natural Earth land overlay is for orientation, not coastal routing.

The [provider viewer](https://tsunami.ihcantabria.com/) labels arrival time in
hours, but the TTT variables lack units and explicit reference time. Their
arrival criterion, source suitability and redistribution terms need confirmation.
Do not compare these levels with station times. In particular the Aitape
earthquake field cannot stand in for the separately timed
[slump](https://nctr.pmel.noaa.gov/PNG/Upng/Davies020411/), nor can a single
component represent the whole Sola sequence. Start source review with Haida
Gwaii and Sulangan. Do not treat file availability as model validation.

## What changed in the atlas

- **Water levels.** Selecting just one day had truncated 22 of 251 station
  series across seven events. Joining 48 verified archive members restored
  22,251 rows (481,432 → 503,683 across the 13 schema-2 bundles). Monterey
  for Maule now has 2,160 samples. The 229 single-file traces are byte-identical.
  Among the joined records, 38 repeated timestamps each have two matching
  values. Keep both rows for inspection, draw one and exclude ambiguous
  times from coverage. Supported minute bins increased from 22,760 to 44,966.
  The [41-event audit](observations.csv) contains only seven of these repairs:
  [all 63 served records](record-qc.csv) now match the stated support metrics.
- **Japan.** A chart derived from the [JMA bulletin](https://www.data.jma.go.jp/eqev/data/bulletin/tsunami_e.html)
  and [directory](https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/stat_e.txt)
  shows 201 complete minute-level reports at 186 distinct event/elapsed instants
  across 16 candidate events. A code and bulletin line identify a report within
  an event. Use the exact Tokachi appendix for its two special codes. The chart
  uses nominal degree-minute positions and JMA's own origin. It does not assert
  surveyed positions, site continuity or verified wave onsets. Contributing
  owners appear with the reports. Internal use only; check [JMA terms](https://www.jma.go.jp/jma/en/copyright.html)
  and third-party permissions before any distribution.
- **Unlocated reports.** The clock now includes 308 [unplotted NTWC reports](unplaced.csv)
  in 20 events, including 214 with estimates and 94 report-only rows. Among
  those 214, 105 labels match one coordinate in other events, 13 match
  conflicting coordinates, and 96 have no exact match. Of the 118 matches,
  88 rely only on later events. No new coordinate was assigned. JMA and NTWC
  changes overlap: together they affect 28 events, 23 without published contours.

## Candidates still on hold

Of [104 coastal windows](coastal-candidates.csv), eight of the 35 events without
loaded traces have three or more candidates passing the tentative 80% coverage
and one-hour continuous support screen. Four have three or more fully clear
windows: Chiniak (7), Manokwari (5), Tokachi-Oki (4) and Tonga 2006 (3).
[Station support](coastal-events.csv) alone does not verify historical instrument
identity, datum or reuse. Kodiak Island 9457292 has 343/360 clear samples;
Old Harbor 9457527 ended in 2009 and is not the 2018 record.

[Offshore screening](offshore-events.csv) found unambiguous numbers in 840
of 1,132 event–file windows. The 645 with gaps no greater than 900 seconds
do not necessarily have uniform cadence. [DART 46409](offshore-46409.csv)
has 482 unambiguous timestamps, but nine conflicting times and no recovered
recorder series. Confirm deployment, units, cadence and quality before replay.
All [18 clock diagnostics](clock-candidates.csv) reproduced; none was used
to change the source times.

## Reproduction

Use the project Python environment and fresh output paths. The retained source
files, local demo bundles and model grids are not distributed with the code.
Here `SOURCE` is the checkout holding the waveform foundation, and `OUT` a
fresh scratch directory. Build display records as described in the
[demo contract](../../../../docs/data/demo-bundle.md#records-schema-2-display-slices)
and rebuild the event index before auditing the served files.

```sh
python -m scripts.story.screen_pacific_observations --source-root "$SOURCE" --output-dir "$OUT/qc"
python -m scripts.story.qualify_replay_candidates --source-root "$SOURCE" --output-dir "$OUT/candidates"
python -m scripts.story.build_jma_replay --source-root . --output "$OUT/jma.json"
python -m scripts.story.screen_unplaced_reports --served-data app/demo-public/data --output "$OUT/unplaced.csv"
python -m scripts.story.screen_tsusy --out "$OUT/native-grids.csv"
python -m scripts.story.preview_tsusy --output "$OUT/player"
python -m http.server 4198 --bind 127.0.0.1 --directory "$OUT/player"
```

The grid census is offline by default. Its optional `--fetch` reads missing
public catalog and grid files only. Compare the census to the retained
inventory before rendering. The viewer requires the reviewed inventory and
matching grid hashes. Do not serve the raw cache or put the player in a public build.
