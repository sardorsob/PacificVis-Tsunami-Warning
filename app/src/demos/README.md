# Descriptive station demos

In **All events**, select a row or tap a star to open **Map**. If a wave
animation is available, it starts when the map is ready. Drag the lens or
use Previous and Next to preview earthquakes without starting playback.
**Compare** shows station records side by side. **Reported times** lists
the source reports. **Take the tour** is optional.
This is an internal research demo, not an operational warning interface.

The local index has 49 events with reported-times files, 14 with station
records and eight with published travel-time contours. The Tōhoku records
bundle preserves 143,655 observations at ten stations, including source
blanks, off-grid timestamps, zeros and publisher QC. Published estimates and
source-reported times are labelled separately. The app does not validate
physical arrivals or calculate warning lead time. The continuous NCTR field
remains unavailable; no contour or image is used as a substitute for it.

## What plays on the map

- **Simulation (33 events, local development only).** The IH-Tsusy model
  from IHCantabria shows how the modeled area grows. The percentage is
  relative to the highest model level in that event, not hours, wave height
  or the fraction of ocean reached. Switch to **Station reports** to read
  the independent station clock. The model is not a reconstruction of
  observed arrivals.

- **Published estimates (8 events).** In Tōhoku, seek to 3 h. The new
  3 h line is pale blue, while the 1 h and 2 h lines have deepened. Each
  line stays on its published path. Read the numbers for elapsed hours;
  the changing blue is not wave height. Lines after 24 h are dashed.
- **Calculated travel times (8 events, local development only).** In
  Gisborne, the clock advances in ten-minute steps. Amber means only one
  of two ocean-depth calculations has reached that spot; light and deeper
  blue mean both have. Gray means no estimate is shown. These are elapsed
  times, not observed arrivals, wave heights or a UTC station clock.
  See [calculation and limits](../../../artifacts/eda/story/travel-time-v1/report.md).
  Choose **Compare grids** to pause at the current step. **Resolution**
  groups cells from the same depth grid. **Grid products** compares ETOPO
  2′ and GEBCO 6′. **Bathymetry at 6′** holds the spacing fixed. **Difference** shows the full travel-time gap. Move the map
  under lens A to read the two estimates, then **Exit grids** to return
  to the paused animation. The control requires at least one verified
  local pair. See [all eight comparisons and setup](../../../artifacts/eda/story/grid-sensitivity-v1/eight-events.md).
- **Independent comparisons (32 additional events, local only).**
  In Map, choose **Compare grids** to pause the original animation.
  **Grid products**, **Resolution** and [**Bathymetry at 6′**](../../../artifacts/eda/story/grid-bathymetry-v1/report.md)
  show differences in minutes.
  **Starting cell** shows whether starting one cell north gives an earlier
  or later estimate. The snapshot clock is independent of NOAA contours
  and IH-Tsusy percentages. Three events lack an all-water coarse source
  block, so Resolution and Bathymetry at 6′ stay disabled. See the [results and reproduction
  steps](../../../artifacts/eda/story/grid-scenarios-v1/report.md).
- **[Separate alternatives](../../../artifacts/eda/story/grid-alternatives-v1/report.md) (local only).**
  Choose [**Fine grids 2′**](../../../artifacts/eda/story/grid-review-v1/report.md)
  in any of the 40 events with standard comparisons. This keeps the starting
  cell and spacing fixed while switching depth products.
  **Coastal 4′** works for Maule and Aitape (2002). Lakatoro's 4′ cell contains land.
  In Adak and Gizo, **Compare component grids** uses the named earthquake's
  origin. Exit to return to the original playback step.
- **[Compare point grids](../../../artifacts/eda/story/point-grids-v1/report.md) (local only).**
  At Atico, Manokwari, Sola and Aitape (1998), compare two 2′ estimates
  for one earthquake. Read the source omissions before using the slider.
  Exit returns to the paused frame of the original animation.
- **[Compare regional waves](../../../artifacts/eda/story/regional-wave-v1/report.md) (local only).**
  At Haida Gwaii, Tocopilla or Hojancha, select a five-minute snapshot,
  then choose ETOPO, GEBCO or Difference. Inspect an offshore cell for
  modeled centimetres. Leave the caution mask on to hide small or time-step
  sensitive differences. Close returns to paused playback.
- **Station reports (41 events without NOAA contours).** In Chiniak, choose
  Station reports if the simulation is showing, then seek to 4 h. Amber brackets
  mark the latest positioned reports, including ties. The panel shows the
  next reports separately. NTWC uses elapsed time from the USGS origin;
  NCEI uses its own origin. The UTC clock follows USGS, not NCEI. A point
  marks a reported time, not a validated onset. An open estimate ring
  never advances the report list. No path connects stations.

Of the 41, **34** have multiple report times within at least one source.
The other seven have at most one positioned time per source in the 30-hour
window. See the [event census](../../../artifacts/eda/story/replay-coverage-v1/report.md)
and [five-chart comparison](../../../artifacts/eda/story/chart-registration-v1/report.md)
for coverage and why the atlas does not trace fronts from images.

The white land is a visual mask, not a depth or inundation model. To
rebuild it, obtain the two Natural Earth land ZIPs pinned in
[the builder](../../../scripts/story/build_atlas_land.py), place them in
`data/raw/natural-earth/` and run `python -m scripts.story.build_atlas_land`.
The 1:110 million land is shared; contour views request 1:50 million detail.
The map uses Equal Earth centered on 160° W.

## Explore the recovered records

Select Ishigaki (3 May 1998), then open **Reported times**. Seven JMA instrument
reports have minute-level times, even though no sampled NOAA series
qualified beyond the reference check. Move **Explore an hour** with the
arrow keys or by touch, or open **Hour counts as text**. This changes the
selected hour, not map playback.

The panel covers the 41 events without published contours. NOAA counts
describe [search results](../../../artifacts/eda/story/pacific-evidence-v1/report.md),
not confirmed signals. A single qualifying number counts. The denominators
include searches that returned an error or no file. Offshore counts refer
to distinct event and station-year targets; coastal counts omit reference-only
checks. Legacy files can include edited values.

For 16 events the [JMA check](../../../artifacts/eda/story/pacific-validation-v1/report.md)
supports a chart. Its hours start at JMA’s own origin. A report exactly
one hour later belongs to the second bar. Dates without minutes are not
plotted. These reports may overlap NTWC and NCEI records. The app neither
combines them nor derives new wavefronts from them.

The samples build checks the SHA-256 of the [internal summary](../../../artifacts/releases/story-recovered-evidence-v1.json).
Reproduce it with `python -m scripts.story.release_recovered_evidence` from
the repository root. It uses reviewed aggregate tables, not raw traces.
Changed inputs or display permissions require review before changing the pin.

## Prepare the evidence

The internal demo needs the schema-2 `events.json` and the bundle files it
references under `app/demo-public/data/`. If you already have a verified
local export, use the checkout that contains it. A new Git checkout does
not include these files. Do not point the demo at the raw archive or the
paper's model outputs.

The index covers 56 candidate events. Of these, 54 have reported-times
files and 49 are listed. Five excluded events have reported-times files
but neither a drawable report nor a station record. The other two excluded
events have no reported-times file at all.
The index check rebuilds the five excluded files from released inputs in
a temporary directory. It never fills a missing listed file from staging.

To reproduce the original 54 files, use a checkout containing the verified
local atlas, released arrival tables, and the multi-event viewer catalog
and waveform files. Run from the repository root with an empty output
directory. Keep this staging directory outside the served app:

```sh
uv run --no-sync python -m scripts.story.replay_arrivals --output-root data/interim/story-index
uv run --no-sync pytest -q tests/story/test_arrivals_export.py tests/story/test_events_index.py
```

Seven station manifests changed when the atlas joined daily files into
longer traces. The replay reconstructs the earlier manifests from the
original files in temporary storage and checks their hashes against the
reviewed arrival files. It verifies all 54 outputs before saving them.
It does not overwrite existing staging or change the longer traces.
If staging already exists, run just the tests. With only a serving bundle
and verified staging, the index check can use the five staged exclusions.

For a fresh export against **current** station manifests, use
`python -m scripts.story.build_arrivals` with a separate output directory.
The seven input hashes differ, but reported times, places and station
links must still agree. Neither export establishes physical arrival times.

To rebuild the Tōhoku station-record bundle, use the project environment and
a checkout containing the accepted scientific cache and review receipts.
This command does not acquire data or build the full event index:

```sh
uv run python scripts/story/build_demo_data.py \
  --source-root /absolute/path/to/checkout-with-accepted-cache \
  --output-root /absolute/path/to/this-checkout/app/demo-public/data \
  --config config/story-demo.toml
```

The exporter checks source hashes and refuses an existing destination. For a
replay, choose a fresh output root; do not delete an accepted bundle to rerun it.
Missing or changed inputs fail explicitly, without fixture substitution. See
the [bundle contract](../../../docs/data/demo-bundle.md) for schema, fingerprints,
source terms, processing and reproducibility details.

Generated `app/demo-public/` is ignored and internal-only. Do not commit, deploy
or redistribute it without the separate scientific publication/terms review.
The original [appearance gallery](../samples/README.md) remains a distinct set
of clearly labeled fictional layout studies, never a fallback for missing data.

## Build and open locally

For all 49 animations, use the local development server with the demo data
above, the 33 verified images in `data/interim/tsusy-player/` and the eight
[calculated maps](../../../artifacts/eda/story/travel-time-v1/report.md#reproduce-locally)
in `data/interim/travel-time-v1/ten-minute/`:

```sh
npm --workspace app run samples -- --host 127.0.0.1 --port 4208 --strictPort --no-open
```

Open [the local atlas](http://127.0.0.1:4208/demos.html). The static build
below excludes both sets of local images and their development routes.

To check and serve the static build from the repository root:

```sh
npm run check
npm --workspace app run test:demos
npm run samples:build
python -m http.server 4177 --bind 127.0.0.1 --directory app/dist/samples
```

Open [All events](http://127.0.0.1:4177/demos.html),
[Map](http://127.0.0.1:4177/demos.html?view=explore),
[Compare](http://127.0.0.1:4177/demos.html?view=paired),
[Reported times](http://127.0.0.1:4177/demos.html?view=times) or
[the tour](http://127.0.0.1:4177/demos.html?view=events&step=0).
Only the built sample/demo directory is served. Do not serve the repository,
raw cache or processed-data root. Stop the server with Ctrl+C.

Run the sample build last: the production build clears `app/dist/`, including
its nested sample output. After rebuilding, reload the browser. The production
entry and configuration remain separate and do not load these scientific assets.

`npm run check` runs portable tests, typechecking and the production build;
it requires no ignored scientific bundle. `test:demos` is an explicit real-data
integration suite: it requires the accepted v2 bundle and fails clearly if it
is absent. It never silently skips or creates replacement scientific data.

## Reading and interaction

- Station A is chosen through the native selector, the named map buttons or
  the named previous/next targets; B is pinned separately. B is never A: when
  A lands on B, B moves to the first other station, visibly.
- The station views share A, B, UTC window, product and the clock. The URL holds
  their state (`view`, `event`, `selected`, `pinned`, `window`, `product`, `t`,
  `cmp`, `step`, `at`, `z`, `from`) and restores it on reload and Back at any
  screen size. Switching views keeps the moment: Back returns to it.
- Move the lens over open water to inspect the map without a station A trace.
  A pinned B stays visible during comparison. The map never fills open water
  with measurements from the nearest instrument.
- Traces use actual points, UTC x-axes and station-local y-scales. Coastal level,
  DART water column and retrospective publisher residual/fitted products are
  not interchangeable amplitudes. Unavailable products are not substituted.
- `source_full` has station-specific bounds, not a common comparison period.
  Source blank, absent exact-grid timestamp, off-grid observation and QC flag
  remain separate. DART cadence is descriptive; coastal grid completeness does
  not apply to it. Missingness causes are not inferred.
- **Rows & sources** opens exact selected-window inputs, provenance and reviewed
  support. Tables keep zero and null distinct, retain flags and page 50 rows at
  a time. Enter a page number for large records. Scroll tables sideways for
  more columns; a focused table region supports arrow-key scrolling.
- With the map focused, Space plays or pauses the active layer. Escape pauses
  playback. With reduced motion, Space advances one model level or one clock hour.
- Native buttons support Enter/Space; disclosures expose secondary controls.
  The evidence dialog initially focuses Close. Close or Escape preserves state
  and returns focus to its invoking control. No hover, drag, sound or animation
  is required to read the evidence.

## Map: lenses and the published clock

The Tōhoku map shows NOAA/NCEI's published hourly travel-time contours for
11 March 2011. Select a station or move the map under the lens to see the
station's record, coverage and sources. Where available, nearby contour labels
give context for the location, not a station measurement.

**Take the tour** starts from the full event list (step 0), follows Tōhoku
(steps 1–7), visits Illapel (step 8) and returns to All events (step 9).
Use Back to return to the previous selection or filter. Old `view=story` and
`view=radial` links still work. A saved Station lens link with a pinned
reference opens both cards; explicit guided Story links retain their step.

Build the companion map-layers bundle once (it does not change the records
bundle), then build and serve as above:

```sh
uv run python scripts/story/build_map_layers.py \
  --source-root /absolute/path/to/checkout-with-accepted-cache \
  --output-root /absolute/path/to/this-checkout/app/demo-public/data \
  --config config/story-map-layers.toml
```

Open [Map](http://127.0.0.1:4177/demos.html?view=explore). The layers
contract is in [story-map-layers.md](../../../docs/data/story-map-layers.md).

### Events index

The app loads `/data/events.json` first
([contract](../../../docs/data/demo-bundle.md), "Events index"). Build it after
the referenced bundles, with `scripts/story/build_events_index.py`; the index
lives next to them at `app/demo-public/data/events.json` (Git-ignored). The
URL field `event` picks an event; an event-specific view without it uses the
index default (Tōhoku). A plain link opens All events. An unknown
`event` is repaired to the default with a visible note. Each records and layers
manifest is fetched from `<bundle_id>/manifest.json` and checked against the
byte count and SHA-256 the index pins before it is parsed, then against the
entry's event identity, and read by its own `schema_version` (records schema 1
or 2).

Changing **Event** from any view opens that event on Map at the start.
If you paused or moved the map slider, the next dropdown choice stays
paused. Press Play to resume, or select a row or star in All events to
start fresh. Reload, Back and Forward do not start playback. An event
without station records still has a map; Compare explains why there are
no time series to display.

How to read it:

- Contours are **published estimates**: hours after the earthquake, computed by
  NCEI from a point at the epicentre (not the full rupture), first arrival
  wave only, no wave height. They are not a station's arrival and not warning time.
  Hour 0 is the event's USGS origin (05:46:24 UTC for Tōhoku).
- The white line on a record is the clock: a time, not an arrival pick. Points
  after it are dimmed, never removed. Records keep station-local heights.
- The lens names the nearest published contour hour and its closer adjacent hour when available. It
  never interpolates a time or substitutes the nearest station.
- The Tōhoku common-day window covers 11 March UTC (to about +18 h).
  Later clock times say "No record loaded for this time".

Controls: drag or arrow keys move the map under the lens; `[` / `]` change
station; `+` / `−` zoom; the slider seeks. Choose **B** or select **Add lens B** to
open a second lens and record card. Tap B or choose **Make primary** to
swap the stations without changing the clock. A labeled inset indicates
when B cannot sit over its station. Heights keep separate scales. URL fields
`t`, `cmp` and `step` (0–9 or `explore`) restore the view on reload and Back.
On a wide screen with one lens, the map tilts during playback and settles
flat on pause. On small screens the lens fades during station replay to
uncover the coast. With reduced motion there is no tilt, glide or autoplay,
and the play button steps one model level or to the next whole hour.

If the contour layer is missing or fails its checks, the view retains the
available evidence and labels the layer unavailable. Internal use only: the
contour layer's terms are unconfirmed (G2).

## Verification boundaries and limitations

Manifests are validated against their index entry, their own structure, the
schema and the literal release restrictions. Byte count and SHA-256 are checked
before decoding each manifest (against the index) and each asset (against its
manifest). The index itself is not hash-checked; `test:demos` pins its Tōhoku
entry. This establishes integrity relative to the local index, not authenticity
against malicious replacement of the entire bundle. Unknown datums remain
unknown; an empty QC object does not certify a QC pass.

Metadata and geometry load first, then selected/pinned chunks on demand. The
uncompressed export is about 33.7 MB; DART 46411 alone is about 24.7 MB. Its full
109,422-row record is retained, not downsampled. Desktop rendering was checked,
but real-phone memory, network and rendering performance are unmeasured.

Explore was checked in a desktop browser at 1440×900 and 1280×720 and
with a 390×844 phone viewport. Station controls, keyboard map/target activation, pin/clear,
product/window changes, history, retries, paging, zero/blank/off-grid/QC rows and
focus return were exercised. These checks are not a participant usability study
or screen-reader certification. Native dialog boundary traversal into browser
chrome remains unverified.

Existing dependency advisories remain untriaged; dependency remediation and
public deployment are not included. Use the bounded local static preview,
not a publicly exposed development server.
