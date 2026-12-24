# How much does the depth grid change the time off Gisborne?

For the [1 September 2016 earthquake](../travel-time-v1/fields.csv) east of New Zealand
(USGS us10006jbi, 16:37:57.300 UTC), grouping nine depth cells into one changed
calculated travel times by **7.11 minutes on average** in absolute terms.
Switching to a different depth product gave a **6.50 minute** mean absolute
difference. Neither number measures the error against an observed tsunami.

## Two comparisons, one starting point

Both start from the [ETOPO2v2c 2′ grid](../noaa-routing-v1/protocol.md).
The point source (179.1461° E, 37.3586° S), speed law, Earth radius, longitude
wrap and [fast-marching method](../travel-time-v1/report.md) stay fixed.

- **Scale:** combine aligned 3 × 3 blocks of ETOPO into 6′ cells. Average
  signed elevations by spherical area only when all nine are water. Missing
  data take precedence over mixed land and water. This closes some passages:
  73,115 mixed blocks are excluded and 20,287 of 4,234,345 wet cells have
  no connected path from the source. Both source cells are centered at
  179.15° E, 37.35° S, about 1.02 km from the epicentre; the depth changes
  from 1,153 to about 1,256 m. This tests changed depths, connectivity and
  numerical spacing together.
- **Product:** use [GEBCO 2025 6′](../bathymetry-refinement-v1/protocol.md)
  instead. Both spacing and the underlying data change. Subtracting these
  summaries cannot isolate a cause or rank the products.

The [coverage table](coverage.csv) uses 64,800 one-degree geographic strata
with a fixed probe 0.55° east and north of each southwest corner. Each statistic
weights the common finite probes by spherical stratum area, including travel
beyond 30 hours and differences over one hour. These are not independent
observations. Positive means the second grid is later, reversing the sign
of the earlier ETOPO minus GEBCO screen.

| Second grid | Both finite | Both by 30 h | Signed mean | Mean absolute | 90th percentile absolute |
|---|---:|---:|---:|---:|---:|
| Coarsened ETOPO | 42,145 | 35,017 | +7.11 min | 7.11 min | 11.67 min |
| GEBCO | 42,401 | 35,131 | +5.24 min | 6.50 min | 9.56 min |

## What the map leaves out

The display samples containing cells at the centers of 1,720 × 850 Equal
Earth pixels (20 km, 160° W central meridian). Zooming in does not add
measurements. The existing two-product mask admits 882,194 pixels:
both estimates must be finite, away from dry or missing eight-neighbors
and no more than one hour apart. The selected pair must also meet those
conditions and both times must be at most 30 hours. Thus even the scale
view depends on GEBCO for eligibility. Gray does not mean zero difference.
White land is a separate orientation layer. A pair at 108,000 and 108,001
seconds is withheld even though the gap is only one second: the first time
meets the 30-hour limit, but the second exceeds it.

| Second grid | Shown | Withheld | <5 min | 5–<15 min | 15–<30 min | 30–60 min |
|---|---:|---:|---:|---:|---:|---:|
| Coarsened ETOPO | 827,180 | 634,820 | 358,303 | 449,592 | 18,027 | 1,258 |
| GEBCO | 834,211 | 627,789 | 416,526 | 406,216 | 10,019 | 1,450 |

These are **display counts**, not geographic area. The screen favors
agreement. Holding the original mask fixed, moving the selected-pair
limit from 60 to 30 minutes would show 825,922 and 832,761 pixels respectively.
At 120 minutes the counts would be 827,208 and 834,211. These are offline
checks only. Changing the color boundaries to 3, 10 and 20 minutes changes
the most frequent GEBCO class from under 5 to 3–<10 minutes. Read the cell
values before inferring a distinction from the dominant color.

### Three checks on the map

Use the pixel containing each location; the numbers describe its center,
not the exact point or a tide gauge. Indices start at zero from the upper left.

- Epicentre (769, 656): the 2′ estimate is about 171 seconds. The coarse
  and GEBCO times are about 199 and 192 seconds. Both differences are
  under one minute. The sampled center is not the solver's zero-time seed.
- 155° W, 20° N (883, 297): coarsening adds about 7.81 minutes; switching
  to GEBCO adds about 6.91 minutes relative to the 2′ estimate.
- 175° E, 39° S (753, 665): land. Neither pair supplies numbers.

Snapshot steps use the first ten-minute tick at or after each elapsed time.
Difference uses the full pair of times, not the distance between ticks.
The [index](index.json) identifies the sources, exclusions and byte hashes.
Direction, class and sub-minute flags come from unrounded seconds. Display
seconds round up; depths round to the nearest metre.

## Reproduce the pilot

Start with the [retained fields and pinned relief](../travel-time-v1/report.md#reproduce-locally).
Set GRID_ROOT to the checkout containing the relief and RUN to a fresh
directory under data/interim/scale-v1. From the repository root:

```sh
uv run --no-sync python -m scripts.story.audit_grid_pairs --grid-root "$GRID_ROOT" --out "$RUN/input"
uv run --no-sync python -m scripts.story.build_grid_scale --grid-root "$GRID_ROOT" --out "$RUN/scale"
uv run --no-sync python -m scripts.story.audit_grid_gaps --out "$RUN/product"
uv run --no-sync python -m scripts.story.export_grid_pairs --grid-root "$GRID_ROOT" --scale "$RUN/scale" --out "$RUN/export"
cmp "$RUN/export/index.json" artifacts/eda/story/grid-sensitivity-v1/index.json
cmp "$RUN/export/coverage.csv" artifacts/eda/story/grid-sensitivity-v1/coverage.csv
```

Stop on any mismatch. Only the two reviewed Gisborne binaries belong in
`data/interim/scale-v1/approved/` for the loopback preview. Keep them out
of public assets. This diagnostic is separate from the GeoClaw experiment,
station reports and the original animation. It does not estimate wave height,
warning time or a confidence interval.
