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

The original ledger contains 18 exact assets: 17 acquired/checksummed and 1
blocked. Saipan day `.070` and Valparaíso radar are normalization inputs;
Saipan `.071`/`.072` and Valparaíso pressure are coverage-only companions. Only
the continuous NCTR field remains blocked.

## What can be reused?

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
are not installed by cloning the repository. The local catalog has 49 events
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
