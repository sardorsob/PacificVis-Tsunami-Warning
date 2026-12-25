# Data Sources

The [multi-event data guide](data/multi-event.md) describes the expanded NTWC
archive, shared observation records, and separate paper/viewer catalogs. Its
source ledger is
[`artifacts/provenance/paper-source-manifest.csv`](../artifacts/provenance/paper-source-manifest.csv):
2,253 source IDs, including acquisition failures, and 2,124 distinct retained
raw paths. Repeated acquisitions remain explicit; these are not independent
measurements. The original Tōhoku source ledger and baseline below remain
separate and unchanged.

The accepted baseline and Saipan/Valparaíso recovery are documented in
the [primary-source feasibility comparison](research/feasibility.md),
[source-access note](research/source-access-options.md), and
[shared EDA report](../artifacts/eda/shared/2026-10-05-final/report.md).

The original Tōhoku machine-readable inventory is
[`artifacts/provenance/source-manifest.csv`](../artifacts/provenance/source-manifest.csv).
Its required fields and statuses are documented in the adjacent
[`source-manifest.md`](../artifacts/provenance/source-manifest.md).

Planned source classes include authoritative event metadata, tsunami travel-time
or arrival fields, DART and tide-gauge records, bathymetry, coastline context,
and narrowly scoped public-warning records if the final story makes alert-time
claims. A source appearing in research notes is not approved until its manifest
row is accepted and the data proof passes.

The current Tōhoku ledger lists 19 assets, including the Natural Earth
coastline: 18 have checksums and one is blocked. Saipan day `.070` and
Valparaíso radar are normalization inputs;
Saipan `.071`/`.072` and Valparaíso pressure are coverage-only companions. Only
the continuous NCTR field remains blocked.

## What can be reused?

The [standalone Railway candidate](data/railway-atlas.md) contains a
restricted set of newly sampled grid comparisons and source credits.
Its package check applies only to the listed files.

The [regional reuse review](data/regional-reuse.md) covers the two relief
products, recovered pressure data and what the local sample build contains.
Keep the sample directory outside any public deployment.

The atlas and the arrival-time study share a source snapshot at Git revision
`0eeb3a4`. The older `paper-source-manifest*` filenames identify acquisition
ledgers, not fitted models. Keep their versions and paths: station review,
crosswalks and the evidence builders check these exact inputs.

The [v5 ledger](../artifacts/provenance/paper-source-manifest-v5.csv) lists
2,738 source entries: 2,658 candidates, 78 blocked and two rejected. These
are acquisition dispositions, not independent observations or permissions
to republish. They use a different denominator from the original Tōhoku proof.

| Material | Handling for a data release |
| --- | --- |
| USGS origins, NTWC reports and NCEI records | Identify each product and contributing source. Preserve native time bases, IDs and units. Do not equate a reported time with a verified onset. |
| NOAA travel-time contours, DART and CO-OPS records | Check the exact layer or station product, credit and supplier terms; an archive listing alone is insufficient. |
| IOC/SHOA, UHSLC, archived station pages and original documents | Retain provider attribution, access restrictions and checksums. Where redistribution is unresolved, supply references rather than cached bytes. |
| IHCantabria IH-Tsusy animations | Local review only. Do not bundle the frames or derived playback assets without separate clearance. |
| ETOPO, GEBCO, coastline and computed travel-time grids | Record the exact input versions, credit and derivative terms separately. Grid differences are sensitivity checks, not observational error estimates. |
| Model outputs, row-level targets, evaluation splits and private run stores | Outside the atlas distribution. Keep the reserved outcomes sealed. |

Raw caches, processed tables, rendered demo inputs and local simulations
are not installed by cloning the repository. The [v2 research snapshot](data/atlas-dataset-v2.md)
covers all 106 public event IDs. It adds 1,683 NCEI reports and 86 station
inventory entries for Kamchatka. Provider rights and station time bases
remain unresolved. The original viewer catalog has 49 events
with reported-time files, 14 with station records and eight with published
contours. The station and contour subsets can overlap. See the
[demo data guide](data/demo-bundle.md) for the distinctions between layers.
The shared [data guide](data/multi-event.md) describes the historical
consumer packages; their internal table names have not changed.

Before distributing any subset, create an explicit list of permitted files,
including source URLs, version, attribution, applicable terms and checksums.
Exclude credentials, reserved information and internal paths. Rebuild the
catalog from that subset and test it without local caches. Neither the
existing manifests nor a successful integrity check constitute a public
dataset release.

## Check a snapshot before sharing it

The [data redistribution list](data/redistribution.json) starts empty.
From the repository root, run `python -m scripts.release_inventory HEAD`.
The JSON report identifies the commit, lists every tracked path and gives
the byte count and SHA-256 for each blob. It reads local Git objects, not
uncommitted edits, ignored downloads or past versions of removed files.
Keep the report local: paths alone can disclose internal information.

An eligible file needs its exact `path`, `sha256`, public `source` URL,
`version`, applicable `terms` and `credit` in the same commit's list.
Review the actual product and its contributors before adding an entry.
Do not include credentials or signed links. A match records a decision;
the checker cannot grant rights or certify that content is private or safe.
An unknown source or changed digest means withhold the file.

### What the tracked files contain

| Material | Reason to keep it out of a general export |
| --- | --- |
| Story follow-ups v1–v3 | Each copy of `signal-windows.csv` contains the same 4,649 rows, including 4,272 Valparaíso radar rows. The same folders repeat 140 source QC rows and 336 off-grid Saipan rows. These are not three independent samples. Check the [IOC facility conditions](https://www.ioc-sealevelmonitoring.org/disclaimer.php) and the originator's terms for the exact product. |
| Shared EDA | The two copies of `raw-traces.csv` each contain the same 62 original NOAA DART lines, including missing-value markers. They are not just summary statistics. |
| Story playback | The viewer directly imports [201 JMA directory reports](../artifacts/releases/story-jma-replay-v1.json) and [recovered evidence summaries](../artifacts/releases/story-recovered-evidence-v1.json). Both explicitly disallow public release. Omitting the local data directory alone does not remove these imports. |
| Map artwork | The two land fills are derived from Natural Earth land polygons, not the coastline ledger entry. The [builder](../scripts/story/build_atlas_land.py) records archive versions and hashes. [Natural Earth's public-domain terms](https://www.naturalearthdata.com/about/terms-of-use/) do not cover station data or model output. |
| Run logs and manifests | Some include workstation paths or references to restricted inputs. Keep the originals for local reproducibility. |

An ordinary clone carries history, including files absent from the latest
tree. Review the exact files in a separate snapshot before sharing anything.
