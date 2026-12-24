# Bathymetry at 6′

Across 37 earthquakes, the median of the event-level mean absolute travel-time
differences was **2.70 minutes**. The event means ranged from 1.96 minutes
(‘Ohonua, 2009) to 4.15 minutes (Nemuro, 2004). GEBCO gave an earlier
area-weighted mean in every event. Individual locations can show the opposite
direction. These differences do not establish which model is more accurate.

## What the map compares

Choose **Compare grids → Bathymetry at 6′**. Switch between **ETOPO 6′** and
**GEBCO 6′** at the same elapsed time, or choose **Difference** for the
absolute gap in minutes. Lens A shows which estimate comes first and the
depth in each grid. The [per-event table](coverage.csv) uses GEBCO minus
ETOPO for signed changes. A negative mean indicates earlier GEBCO times.

Both models start in the same 6′ cell containing the catalog epicenter at
the same time zero. They use the same [spherical fast-marching solver](../../../../analysis/story/fast_marching.py).
The [ETOPO2v2c input](../noaa-routing-v1/protocol.md) combines 3 × 3 cells
by spherical area only when all nine are wet. The [GMT GEBCO 2025 grid](../bathymetry-refinement-v1/protocol.md)
uses a 31.5 km Gaussian filter. Equal spacing leaves differences in source
surveys, filtering, depths, land masks and connected water routes. Even
paths to a shared destination can differ. No common vertical datum is assumed.

The eligible set combines the [eight original events](../grid-sensitivity-v1/eight-events.md)
and [29 more with an all-water coarse start](../grid-scenarios-v1/report.md).
Lakatoro (1999), Aitape (2002) and Maule (2010) have mixed source blocks.
Nine other animations remain outside grid comparisons. No source was moved.
Published contours, IH-Tsusy playback and source reports are separate from
these point-source simulations. The comparison cannot validate observed
onset, warning lead time or wave height.

## Why map coverage differs from the table

The table compares unrounded times directly at 42,093 common finite probes
per event. Each probe lies 0.55° north and east of the southwest corner of
a one-degree stratum. We weight by spherical stratum area, then give each
event one vote in the median. The means include long routes and large gaps.
They describe sampled ocean locations, not the distribution of coastal impacts.

The map samples 20 km Equal Earth pixels. Both 6′ calculations must reach
open water within 30 hours and agree within 60 minutes. The original ETOPO
2′ and GEBCO 6′ pair must also pass the open-water and 60-minute checks.
The 30-hour limit applies only to the selected pair. These screens favor
agreement. Gray cells have no displayed estimate. A zero gap means equal
modeled times. The color bands and direction use unrounded seconds.

## Reproduce locally

Use the pinned event catalog in `app/demo-public/data/events.json`,
the retained native fields and masks in `data/interim/travel-time-v1`,
the original `scale-v1/eight-v1` and `grid-scenarios-v1` inputs under
`data/interim`, and the pinned `data/raw/gebco/earth_gebco_06m_p.grd`.
The [index](index.json) records field and output hashes. The builder reads
existing fields without rerunning the solver. Choose a fresh output directory.

```sh
out=data/interim/scale-v1/bathymetry-check
.venv/bin/python -m scripts.story.build_grid_bathymetry --output-root "$out"
for file in index.json coverage.csv; do
  cmp "$out/artifacts/eda/story/grid-bathymetry-v1/$file" "artifacts/eda/story/grid-bathymetry-v1/$file" || exit 1
done
```

After both comparisons pass, copy the verified local payloads without
replacing existing files. Restart the loopback samples server to discover them.

```sh
mkdir -p data/interim/scale-v1/approved
cp -n "$out"/data/interim/scale-v1/approved/*.bathymetry.bin data/interim/scale-v1/approved/
npm --workspace app run samples -- --host 127.0.0.1
```

Keep the inputs and binary payloads local. This analysis grants no
redistribution permission.
