# Pacific Tsunami Warning Time

An internal atlas for exploring published travel estimates, source-reported
times, and available station records across historical Pacific tsunamis.
The guided tour starts with the 2011 Tōhoku event and shows how timing evidence
varies by place and source. This is a retrospective visual story, not an
operational warning system or a public data release.

## Explore the atlas

Start at **All events**. Select an event to open **Map**, use **Compare** to
read station records side by side, or open **Reported times** to see the
source reports. **Take the tour** is optional. The
[viewer guide](app/src/demos/README.md) explains the layers, controls, keyboard
operation, and evidence behind each view.

The verified local catalog lists **49 events** with reported-times files.
**14** have sampled station records, and **eight** have published NOAA/NCEI
travel-time contours. These evidence subsets can overlap. The Tōhoku bundle
contains 143,655 accepted observations from four DART stations and six
coastal gauges. Not every report has a mapped location or a usable station trace.
An absent record or layer does not establish absence of a tsunami signal.

| Map layer | Local coverage | How to read it |
| --- | --- | --- |
| Published estimates | Eight events | NOAA/NCEI contour labels give model travel time in elapsed hours, not wave height or a measured onset. |
| IH-Tsusy simulation | 33 events, local development only | Playback shows IHCantabria model levels relative to the largest level in that event, not hours, wave height, or the fraction of ocean reached. |
| Calculated travel times | Eight events, local development only | Colors show when one or both depth-grid calculations reach a cell. Gray is withheld, not zero. See the [calculation and limits](artifacts/eda/story/travel-time-v1/report.md). |

**Compare grids** is available locally for 40 events: the
[eight calculated-map events](artifacts/eda/story/grid-sensitivity-v1/eight-events.md)
and [32 additional events](artifacts/eda/story/grid-scenarios-v1/report.md)
with published estimates or simulation playback. Available comparisons vary
by event. Differences show sensitivity to the depth product, grid resolution,
or model starting cell; they are not uncertainty bounds, observational error
estimates, or corrections to the original layer.

Published estimates, individual source reports, and sampled records are
different evidence. The NTWC display can subtract a published estimate from a
reported time on the same eligible source row. NCEI native durations and JMA
times keep their own source origins rather than being combined with that
comparison. None of these values establishes validated physical onset, wave
height, inundation, or actionable warning lead time. The continuous NOAA
PMEL/NCTR field remains unavailable; no contour or image substitutes for it.

## Open locally

Use Python 3.12, `uv` 0.11.26, Node.js 24.18.0, and npm 11.16.0.

```sh
uv sync --locked
npm ci
```

The full atlas needs a verified local schema-2 index and its referenced files
under `app/demo-public/data/`. A Git checkout does not include that bundle,
the local simulation frames, or the calculated grids. Follow
[Prepare the evidence](app/src/demos/README.md#prepare-the-evidence) for
checked replay and export instructions. Do not substitute fixtures for missing
science or serve the raw archive.

With the verified local inputs in place:

```sh
npm --workspace app run samples -- --host 127.0.0.1 --port 4208 --strictPort --no-open
```

Open [the local atlas](http://127.0.0.1:4208/demos.html). The
[local static-build recipe](app/src/demos/README.md#build-and-open-locally)
excludes development-only playback assets. The
[appearance gallery](app/src/samples/README.md) uses fictional layout examples;
it is not an alternative source of scientific records.

Run the repository checks:

```sh
uv run ruff check .
uv run pyright
uv run pytest -q
uv run python -m pipeline.provenance artifacts/provenance/source-manifest.csv
uv run python -m pipeline.provenance artifacts/provenance/story-source-manifest.csv
npm run check
```

The frontend checks above are portable. For the accepted atlas bundle, run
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

With the verified local inputs above, build the [local dataset](docs/data/atlas-dataset.md)
once from the repository root:

```sh
uv run --no-sync python -m scripts.story.build_dataset
```

Open `data/processed/story-dataset-v1/` for 49 events, 1,911 reports,
1,531 places and 261 station entries with coverage. Start with `reports.csv`.
Keep reports without a location when joining places on `event_id` and
`site_id`. These are historical reports and estimates, not verified physical
arrivals. The export contains no waveforms and is not for redistribution.

The builder refuses to overwrite a snapshot. To check an existing copy
against the reviewed v1 checksums, run this Python code from the repository root:

```python
import json
from hashlib import sha256
from pathlib import Path

folder = Path("data/processed/story-dataset-v1")
raw = (folder / "manifest.json").read_bytes()
expected = "563bdf9bca33e477d73dca3e3065f7dd23fb8e9b1d12cb39fec61a465ba5ef76"
if sha256(raw).hexdigest() != expected:
    raise SystemExit("Unexpected v1 manifest")
manifest = json.loads(raw)
for item in manifest["outputs"]:
    data = (folder / item["path"]).read_bytes()
    if sha256(data).hexdigest() != item["sha256"]:
        raise SystemExit(f"Check {item['path']}")
print(manifest["counts"])
```

## Relationship to the arrival-time study

The paper and statistical modeling now live in the separate local sibling
`Tsunami-Arrival-Time-Research`. The two repositories share reviewed source
data at Git base `0eeb3a4`. The atlas keeps the acquisition ledgers—including
the historical `paper-source-manifest*` filenames—and source-factual
processing. It does not contain or display the paper's fitted results, figures,
or prose. The shared source use is not an independent measurement or analysis.

## Release and reuse

The local atlas bundle, raw and processed caches, and simulation assets
remain outside Git. No deployment or public dataset is implied by the
repository or a successful build. Before redistributing an asset or derivative,
review exact provider terms and credit, and build a reviewed allowlist of
permitted files. The [reuse audit](docs/data-sources.md#what-can-be-reused)
explains what must be checked. No repository-wide license has been selected.

For current tsunami information, follow official local authorities and warning
centers.
