# Coastal grid experiment: ETOPO2v2c at 4′

The fixed 4′ mask admits two of the three starts held by the 6′ mask. Lakatoro remains held. This is a separate research sensitivity test: no display comparison, rerouting, or change to the atlas's standard 6′ resolution results.

| Event | 6′ source block | 4′ source block | Common finite probes | Mean 4′ − 2′ (min) | Mean absolute gap (min) |
| --- | --- | --- | ---: | ---: | ---: |
| Maule 2010 | 6/9 wet (mixed) | 4/4 wet (wet) | 42365 | 3.281 | 3.313 |
| Lakatoro 1999 | 7/9 wet (mixed) | 3/4 wet (mixed) | — | — | — |
| Aitape 2002 | 3/9 wet (mixed) | 4/4 wet (wet) | 42365 | 6.334 | 6.338 |

Read the [run data](results.json) for the exact sources and blocks, reachability, paired and unpaired probe counts and areas, and local field checksums. The minus sign means the 4′ run arrives earlier in the area-weighted mean.

## Methods and limits

We use the NOAA NGDC 2006 ETOPO2v2c 2′ cell-registered relief ([source, version, and pinned ZIP](../noaa-routing-v1/protocol.md)). The archived ZIP was retrieved on 16 December 2026. Elevations are signed meters, −32768 is NoData, and axes are geographic longitude and latitude in degrees. No new datum or survey precision is inferred.

We group 2×2 native cells from the global southwest corner. The coarse coordinates are the actual centers of those blocks. All four elevations must be finite and negative; then we weight depths by spherical cell area. Missing takes precedence over dry and mixed; blocked cells never receive a depth. The 6′ column describes the corresponding 3×3 source block, not a new 6′ run.

The origin and epicentre stay fixed. Each resolution seeds zero elapsed seconds in the containing cell, whose center can differ by resolution. The fast-marching calculation uses long-wave speed √(9.81 × depth in meters) on a sphere of radius 6,371 km. Its finite cells must match the independently labeled four-connected source component with longitude wrap only. Held cases have no 4′ field and no paired statistics.

Both grids sample the same 64,800 one-degree strata, each +0.55° from the southwest corner. We sample containing cells without interpolation and weight by spherical stratum area. The reported differences use all probes finite in both runs, without screen filters for coast, elapsed time, or agreement. The 30-hour counts in the run data describe coverage only; they do not filter the differences. The means do not describe every region, and the 4′ mask may close water paths present at 2′.

The experiment does not locate a rupture, establish which resolution is more accurate, or predict observed arrival, wave height, or warning lead time.

## Reproduce

From the repository root, set `GRID_ROOT` to the directory containing the pinned ZIP under `data/raw/etopo`. Use unused run names:

```sh
.venv/bin/python -m scripts.story.coastal_scale --grid-root "$GRID_ROOT" \
  --out data/interim/coastal-scale-v1/recheck \
  --report artifacts/eda/story/coastal-scale-v1/recheck
cmp artifacts/eda/story/coastal-scale-v1/{results.json,recheck/results.json}
```
