# Tsunami Propagation Explorer

How does the shape of the seafloor change the time a tsunami takes to cross the Pacific?
Explore **106 selected earthquakes from 1996 to 2026** in an interactive map
developed for the **PacificVis 2027 Visual Data Storytelling Contest**.

**[Launch the explorer](https://tsunami-propagation-explorer.vercel.app/)** · **[Field guide on GitHub Pages](https://sardorsob.github.io/Tsunami-Propagation/)** · [Search events](https://tsunami-propagation-explorer.vercel.app/events/) · [Sources and methods](https://tsunami-propagation-explorer.vercel.app/credits.html) · [Cite the software](CITATION.cff)

| What you can explore | Coverage | Access |
| --- | --- | --- |
| [Public tsunami map data](https://sardorsob.github.io/Tsunami-Propagation/data/) | 106 earthquakes from 1996 to 2026. Compare travel estimates for 97 and offshore depths for nine. | Open in a browser or use the [469 map files](app/atlas/maps). |
| [Local tsunami MCP server](https://sardorsob.github.io/Tsunami-Propagation/mcp/) | Six read-only tools for 106 earthquakes, 3,594 reports and 347 station entries. | Requires the [verified v2 snapshot](docs/data/atlas-dataset-v2.md), a local client and a local model. |

[![Tsunami Propagation Explorer showing Pacific earthquake locations](app/arcade-railway/atlas-card.png)](https://tsunami-propagation-explorer.vercel.app/)

**For historical exploration only. Never use these maps for warnings or evacuation decisions.**

## Try a comparison

Open [Tōhoku, Japan, 11 March 2011](https://tsunami-propagation-explorer.vercel.app/events/2011-03-11-tohoku-japan-054624/).
Select **Open travel time map**, advance the clock, then open **Compare grids**.
Choose **Fine grids 2′** to compare ETOPO and GEBCO at the same spacing.
Switch to **Difference** to see where the estimates diverge. A gap between models
cannot tell you which one was closer to the historical arrival.

For a different question, open [Haida Gwaii, Canada](https://tsunami-propagation-explorer.vercel.app/events/2012-10-28-haida-gwaii-canada-030408/).
Here you can compare offshore depths in metres. There is no travel clock.

| What you want to do | Where to start |
| --- | --- |
| Explore the public maps | [Open the website](https://tsunami-propagation-explorer.vercel.app/) or [build it from a clean checkout](#public-arcade-map) |
| Compare station records and arrival reports | [Run the research edition](#open-locally) with verified local inputs |
| Check a published estimate against a report | [Reproduce the Crescent City example](#query-the-tsunami-dataset-from-the-command-line) |
| Query the research snapshot offline | [Local MCP server](#local-tsunami-mcp-server) or [CSV tables](#explore-the-tables-without-the-map) |
| Review data provenance and permissions | [Sources and reproduction](#sources-and-reproduction) |

## Research edition

For the 2011 Tōhoku tsunami, the US National Tsunami Warning Center (NTWC)
listed **15:23 UTC** as the estimate for Crescent City, California, and
**15:34 UTC** as the reported arrival. The report was 11 minutes later than
the estimate. That gap does not measure how much warning residents had.

The research viewer and [read-only MCP server](#local-tsunami-mcp-server)
use verified local files. The complete dataset is not included in a Git checkout.
Some tracked analysis files and viewer inputs contain source excerpts.

Start at **All events**. The guided tour opens with the 2011 Tōhoku tsunami.
Select an event to open **Map**, use **Compare** to read station records
side by side, or open **Reported times** to see the
source reports. **Take the tour** is optional. The
[viewer guide](app/src/demos/README.md) explains the layers, controls, keyboard
operation, and evidence behind each view.

All 49 events in the original research snapshot have timing tables, **14** have sampled station records, and
**eight** have published NOAA/NCEI travel-time contours. The Tōhoku bundle
contains 143,655 accepted observations from four DART stations and six
coastal gauges. Not every report has a mapped location or a usable station trace.
An absent record or layer does not establish absence of a tsunami signal.

### How to read the tsunami travel time maps and simulations

| Map layer | Local coverage | How to read it |
| --- | --- | --- |
| Published estimates | Eight events | NOAA/NCEI contour labels give model travel time in elapsed hours, not wave height or a measured onset. |
| IH-Tsusy simulation | 33 events, local development only | Playback shows IHCantabria model levels relative to the largest level in that event, not hours, wave height, or the fraction of ocean reached. |
| Calculated travel times | Eight events, local development only | Colors show when one or both depth-grid calculations reach a cell. Gray is withheld, not zero. See the [calculation and limits](artifacts/eda/story/travel-time-v1/report.md). |

**Compare grids** is available locally for 40 events: the
[eight calculated-map events](artifacts/eda/story/grid-sensitivity-v1/eight-events.md)
and [32 additional events](artifacts/eda/story/grid-scenarios-v1/report.md)
with published estimates or simulation playback. All 40 can compare depth
products and [move the starting cell north](artifacts/eda/story/grid-north-v1/report.md).
For 37, **Resolution** changes the spacing within ETOPO, while
[**Bathymetry at 6′**](artifacts/eda/story/grid-bathymetry-v1/report.md)
compares ETOPO and GEBCO at the same spacing, starting cell and time.
Depth processing and connected ocean routes still differ.
At Lakatoro (1999), Aitape (2002)
and Maule (2010), the coarser starting cell contains land and water.
[**Fine grids 2′**](artifacts/eda/story/grid-review-v1/report.md) compares
ETOPO and filtered GEBCO at 2′ for all 40 events. Aitape (2002) and Maule also
have a [4′ coastal alternative](artifacts/eda/story/grid-alternatives-v1/report.md).
These local alternatives leave the standard total at 154 of 196 pairs.

Differences show sensitivity to the bathymetry (ocean depth) product,
grid resolution, or model starting cell. They are not uncertainty bounds,
observational error estimates, or corrections to the original layer.

**All 49 original events have a local interactive comparison.** Of these, 46 compare travel times. In addition
to the 40 standard events and two single components, [Compare point grids](artifacts/eda/story/point-grids-v1/report.md)
isolates an earthquake at Atico, Manokwari, Sola and Aitape (1998).
For Haida Gwaii, Tocopilla and Hojancha, [Compare regional waves](artifacts/eda/story/regional-wave-v1/report.md)
shows modeled offshore sea-level change under two bathymetry products.
These three scenarios cannot establish historical arrival times.

Nine events have playback without a standard grid comparison. For four, at least one
grid places the epicenter in a land cell. The [USGS files](artifacts/eda/story/finite-fault-v1/report.md)
include [offshore samples](artifacts/eda/story/offshore-source-v1/report.md),
but those samples do not tell us where to start a wave. Four more involve
[multiple earthquakes](artifacts/eda/story/compound-source-v1/report.md).
For Adak and Gizo, **Compare component grids** isolates one earthquake
on its own clock. At [Aitape in 1998](artifacts/eda/story/aitape-source-v1/report.md), a delayed
underwater landslide complicates the timing.

Published estimates, individual source reports, and sampled records are
different evidence. The NTWC display can subtract a published estimate from a
reported time on the same eligible source row. NCEI native durations and JMA
times keep their own source origins rather than being combined with that
comparison. None of these values establishes validated physical onset, wave
height, inundation, or actionable warning lead time. The continuous NOAA
PMEL/NCTR field remains unavailable; no contour or image substitutes for it.

## Public Arcade map

The public edition opens on **All events**. Select **Search** to find an
earthquake by place, UTC date or USGS ID. Try `2011 Japan`, `Tohoku` or
`Shingū 2004`. The last example has two events on the same day. Check the UTC
time before opening a map. Filter by map type and grid comparison, then
choose a result to open the map or **Details** to read about the event.

The [469 map files](app/atlas/maps) include 460 travel-time comparisons
across 97 earthquakes and nine depth-only maps. The [2019–2026 extension](docs/data/modern-events.md)
adds 57 earthquakes, including [Kamchatka in July 2025](https://tsunami-propagation-explorer.vercel.app/events/2025-07-29-kamchatka-peninsula-russia-232452/)
and [Sanriku in April 2026](https://tsunami-propagation-explorer.vercel.app/events/2026-04-20-sanriku-japan-075258/).
The local v2 dataset and MCP use the same 106 event IDs. Station traces, Lens B, reported arrivals
and regional wave playback remain in the local research edition. See the
[methods and credits](app/arcade-railway/credits.html) for interpretation and limits.

For Vercel, import this Git repository and set **Root Directory** to
`app`. Leave the install, build and output settings at their defaults.
[app/vercel.json](app/vercel.json) selects Vite, runs `npm ci --include=dev`
and `npm run build`, and publishes only `dist-arcade`. No credentials,
database, container or manual data upload are needed.

To preview the same static site from a clean checkout, use Node.js 24,
npm and Python 3 with its standard library. From the repository root, run

```sh
cd app
npm ci --include=dev
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Open [the public preview](http://127.0.0.1:4173/) or browse the
[event directory](http://127.0.0.1:4173/events/). The directory, event
details, [methods](http://127.0.0.1:4173/methods/),
[data coverage](http://127.0.0.1:4173/data/),
[developer guide](http://127.0.0.1:4173/developers/) and
[local MCP setup](http://127.0.0.1:4173/mcp/) work without JavaScript.
Search and the interactive map require JavaScript.

Shared links to `/demos.html?view=explore&event=…` open the same app. The build
checks the event index, page links, sitemap, decoded map checksums and output
inventory. Keep `app/dist/samples`, `app/demo-public` and the research
checkout private.

### GitHub Pages field guide

The [field guide](https://sardorsob.github.io/Tsunami-Propagation/) lives in
[`site/`](site). Compare Tōhoku, Maule, the Samoa Islands, Gisborne and Chiniak
at 2, 6 and 10 hours on the same Pacific map. The guide links to all 106
earthquakes and works without JavaScript.
Preview it with `python3 -m http.server 8080 --bind 127.0.0.1 --directory site`.

GitHub Pages serves the root of the `gh-pages` branch. After committing and
pushing guide edits on `main`, publish only the site directory from that revision
with `git subtree push --prefix=site origin gh-pages`.

## Open locally

Use Python 3.12, `uv` 0.11.26, Node.js 24.18.0, and npm 11.16.0.

```sh
uv sync --locked
npm ci
```

The research edition needs a verified local schema-2 index and its referenced files
under `app/demo-public/data/`. A Git checkout does not include that bundle,
the local simulation frames, or the original full-resolution calculations. Follow
[Prepare the evidence](app/src/demos/README.md#prepare-the-evidence) for
checked replay and export instructions. Do not substitute fixtures for missing
science or serve the raw archive.

With the verified local inputs in place:

```sh
npm --workspace app run samples -- --host 127.0.0.1 --port 4208 --strictPort --no-open
```

Open [the local explorer](http://127.0.0.1:4208/demos.html). The
[local static-build recipe](app/src/demos/README.md#build-and-open-locally)
excludes development-only playback assets. The
[appearance gallery](app/src/samples/README.md) uses fictional layout examples;
it is not an alternative source of scientific records.

Run the repository checks (use `uv sync --locked --inexact --group mcp` first
to include the optional MCP tests):

```sh
uv run --no-sync ruff check .
uv run --no-sync pyright
uv run --no-sync pytest -q
uv run --no-sync python -m pipeline.provenance artifacts/provenance/source-manifest.csv
uv run --no-sync python -m pipeline.provenance artifacts/provenance/story-source-manifest.csv
npm run check
```

The frontend checks above are portable. For the accepted research bundle, run
`npm --workspace app run test:demos` separately; it requires the real local
bundle and fails explicitly if it is missing.

## Sources and reproduction

The [source inventory and reuse audit](docs/data-sources.md) identifies the
exact products, provider credits, source terms, and review requirements.
The [multi-event data guide](docs/data/multi-event.md) records the shared data
versions. The [record-bundle contract](docs/data/demo-bundle.md),
[map-layer contract](docs/data/story-map-layers.md), and
[reported-times contract](docs/data/story-arrivals.md) describe the browser's
derived inputs. The [shared Tōhoku audit](artifacts/eda/shared/2026-10-05-final/report.md)
records the original data-quality checks and their limits.

Acquisition uses reviewed contracts with exact URLs, versions, terms, and
checksums. Normalization keeps source units, time basis, and datums and
accounts for rejected records, blanks, gaps, off-grid timestamps, and zeros.
Saipan's original NOAA archive files were recovered from preserved captures;
Valparaíso uses the authenticated IOC research interface. Capture or access
does not grant redistribution rights. Source credentials stay out of Git,
run receipts, and browser exports.

To verify the original Tōhoku acquisition from an already populated cache
without contacting providers, and to normalize from the reviewed acquisition
inventory, use:

```sh
uv run python scripts/acquire_tohoku.py \
  --config config/tohoku-data-proof.toml --root . --run-tag local-acquisition --offline

uv run python scripts/build_tohoku_data.py \
  --inventory artifacts/logs/runs/2026-09-09__1923__valparaiso-reviewed__7576ffb/outputs.json \
  --config config/tohoku-data-proof.toml --root . --run-tag local-build
```

Replay with the exact accepted inputs at their recorded paths. Use a new
destination or run tag rather than overwriting an accepted output.
The [missingness viewer](notebooks/tohoku_missingness.py) reads the saved
diagnostics from [the profiling script](scripts/profile_missingness.py);
it does not acquire or change source records. See the [artifact guide](artifacts/README.md)
for replay receipts and evidence.

## Explore the tables without the map

The [v2 research snapshot](docs/data/atlas-dataset-v2.md) contains 106
events, 3,594 reports, 3,212 place entries and 347 station entries with
coverage. The original 49 and the 57 later events follow different selection
rules. The combined totals cannot establish a trend in tsunami frequency.

Start with the [verified v1 inputs](docs/data/atlas-dataset.md#provenance-and-limitations)
and [extension catalogs, NOAA pages and Kamchatka files](docs/data/modern-events.md#reproduce-the-extension).
A public checkout alone cannot supply them. Both builders run offline.
Skip the first command if you already have the original v1 snapshot.
Neither command overwrites an existing package.

```sh
uv run --no-sync python -m scripts.story.build_dataset
uv run --no-sync python -m scripts.story.build_dataset_v2
```

Open `data/processed/story-dataset-v2/reports.csv`. Keep reports without a
position when joining places on `event_id` and `site_id`. A report can
contain only a maximum-wave time or a field survey. Only 217 of the 1,683
newer reports contain a complete positive travel duration. Read
`ncei_fields` for the separate arrival, maximum and travel components.
These local tables contain no waveforms and cannot be redistributed.

The reviewed v2 manifest has SHA-256
`69bf6fbe373b0f53dc287e3e1ae5bcd79d2d276dc29df25abd2705aeee50747a`.
The reader verifies it and every output before returning results.
Use `python -m scripts.story.query_dataset --dataset v1 describe` for the
[frozen 49-event release](docs/data/atlas-dataset.md). A missing or changed
v2 stops the default query.

## Query the tsunami dataset from the command line

With the v2 snapshot in place, run these commands from the repository root
on macOS or Linux with Python 3.12 or 3.13. The reader checks the manifest
and every output before returning JSON. It needs neither the web app nor
third-party packages.

```sh
python -m scripts.story.query_dataset describe
python -m scripts.story.query_dataset events --query Tohoku
python -m scripts.story.query_dataset reports official20110311054624120_30 --source ntwc --offset 43 --limit 1
```

The last command selects the Crescent City row in both versions. Check that
`site_id` is `coops:9419750` and `reported_minus_estimate_minutes` is `11.0`.
The offset is a position in this snapshot, not a permanent station ID.
Search accepts `Tohoku` or `Tōhoku`. Use the returned event ID to distinguish
earthquakes with the same place name.

```sh
python -m scripts.story.query_dataset places official20110311054624120_30 --limit 5
python -m scripts.story.query_dataset stations official20110311054624120_30
python -m scripts.story.query_dataset coverage official20110311054624120_30 9419750
```

To find the 2025 Kamchatka earthquake and check DART 21419, run

```sh
python -m scripts.story.query_dataset events --query "Kamchatka 2025-07-29"
python -m scripts.story.query_dataset reports us6000qw60 --source ncei --limit 5
python -m scripts.story.query_dataset stations us6000qw60 --offset 60 --limit 10
python -m scripts.story.query_dataset coverage us6000qw60 21419
```

V2 search also accepts a UTC year or date and an extension NOAA event ID.
`events` returns all matches by default. Use `--limit 20 --offset 0` for a
shorter reply. `reports`, `places` and `stations` take a zero-based `--offset` and a
`--limit` of 1–50 (default 20). Only reports accept `--source ntwc` or
`--source ncei`. A known event can have zero stations. An unknown ID
returns an error. Keep station IDs as strings, even when they look numeric.

## Local tsunami MCP server

The optional Model Context Protocol (MCP) server exposes the same six
read-only queries over standard input and output. It verifies the snapshot
at startup and does not listen on a network port.

**Use only with a trusted, fully local client and model.** A client could
forward tool results to a remote provider even when the server runs locally.
Do not send this dataset to a hosted model.

Install the optional dependencies once from the repository root:

```sh
uv sync --locked --inexact --group mcp
```

For a local client, set the working directory to the repository root,
the executable to the absolute path of `.venv/bin/python` inside it, and
the arguments to `["-m", "scripts.story.atlas_mcp"]`. The client starts and
stops the process. Try `events` with `{"query":"Tohoku"}`, then `stations`
with `{"event_id":"official20110311054624120_30"}`. If a client limits
response size, use the command line for complete station coverage records.

For the 106-event snapshot, call `events` with
`{"query":"Kamchatka 2025-07-29"}`, then `coverage` with
`{"event_id":"us6000qw60","station_id":"21419"}`. The 86 new station
entries describe source files whose clock basis remains unresolved. Do
not align them to UTC. To replay v1 instead, start the server with
`["-m", "scripts.story.atlas_mcp", "--dataset", "v1"]`.

## Relationship to the arrival-time study

The paper and statistical modeling now live in the separate local sibling
`Tsunami-Arrival-Time-Research`. The two repositories share reviewed source
data at Git base `0eeb3a4`. The explorer keeps the acquisition ledgers—including
the historical `paper-source-manifest*` filenames—and source-factual
processing. It does not contain or display the paper's fitted results, figures,
or prose. The shared source use is not an independent measurement or analysis.

## How to cite

Use [CITATION.cff](CITATION.cff) to cite Sardor Sobirov’s *Tsunami Propagation Explorer*.
Record the Git commit you used. Credit the [original data providers](docs/data-sources.md)
separately and identify the event, grid and source version behind each result.

## Release and reuse

Git includes the public display grids. The local research bundle, raw and
processed caches, and simulation frames remain outside Git.
A successful build does not clear the files it embeds
for redistribution. See [what the tracked files contain](docs/data-sources.md#check-a-snapshot-before-sharing-it).
No repository-wide license has been selected.

### Rehearse a code-only export

Review the [five pinned files](docs/data/candidate-code.json) and their
[limits](docs/data/candidate-guide.md). From the repository root, run
`git rev-parse HEAD`. Substitute the full commit ID and a **new** directory
outside the checkout in the following command. Use an existing parent
directory you control, without symbolic links or concurrent writers.

```sh
python -m scripts.export_candidate --commit COMMIT_ID --output NEW_DIRECTORY
```

The exporter verifies the listed bytes against the specified commit and
checks the output again after writing. It refuses an existing destination.
If a write is interrupted, treat that directory as incomplete and use a new
one. Check the files manually before sharing: the automated checks catch
only some private information. The preview contains the local reader, CLI,
MCP adapter and guide, **not** the web app, data, Git history or a release
license. It does not alter existing history or publish anything.

For current tsunami information, follow official local authorities and warning
centers.
