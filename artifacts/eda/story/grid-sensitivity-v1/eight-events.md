# How much does the depth grid change travel time?

Across eight earthquakes, the calculated travel time changed by **7.11–10.32 minutes**
on average when we grouped nine ETOPO depth cells into one. Switching from the
same starting grid to GEBCO changed it by **6.07–8.79 minutes**. These ranges
describe the eight event means, not the uncertainty at any one point. We have
not compared these times with observed arrivals.

## Comparing the same ocean locations

Each row starts from ETOPO2v2c at 2 arcminutes (2′). Read each pair of
numbers as **coarsened ETOPO 6′ / GEBCO 2025 6′**. The time columns give
area-weighted mean absolute differences from that starting grid.

| Event and coverage | Origin (UTC) | Source to cell center, km (2′ → 6′) | Pairwise, min | Same points, min | Shown pixels |
|---|---|---:|---:|---:|---:|
| [Ishigaki](usp0008mdk/coverage.csv) | 1998-05-03 23:30 | 1.48 → 6.53 | 10.32 / 8.79 | 10.31 / 8.38 | 758,595 / 765,218 |
| [Shingū](usp000d3ka/coverage.csv) | 2004-09-05 10:07 | 1.49 → 3.72 | 9.83 / 8.37 | 9.83 / 7.95 | 754,852 / 761,198 |
| [Shingū](usp000d3mb/coverage.csv) | 2004-09-05 14:57 | 1.15 → 4.26 | 10.26 / 8.78 | 10.26 / 8.36 | 754,796 / 761,169 |
| [Big Lagoon](usp000dt25/coverage.csv) | 2005-06-15 02:50 | 1.00 → 4.68 | 7.36 / 6.07 | 7.36 / 5.65 | 764,530 / 770,936 |
| [Fox Islands](usp000j3mq/coverage.csv) | 2011-06-24 03:09 | 0.96 → 0.96 | 8.16 / 6.48 | 8.16 / 6.05 | 741,952 / 749,115 |
| [Port-Vila](usp000jeag/coverage.csv) | 2012-02-02 13:34 | 2.08 → 3.13 | 9.23 / 7.90 | 9.23 / 7.49 | 798,033 / 805,077 |
| [Lata](usc000f40j/coverage.csv) | 2013-02-08 15:26 | 1.27 → 4.26 | 8.95 / 8.03 | 8.95 / 7.62 | 783,179 / 789,946 |
| [Gisborne](coverage.csv) | 2016-09-01 16:37 | 1.02 → 1.02 | 7.11 / 6.50 | 7.11 / 6.08 | 827,180 / 834,211 |

- **Pairwise** uses every geographic probe with two finite times: 42,145 for
  coarsened ETOPO and 42,401 for GEBCO, out of 64,800. This includes long
  routes and large disagreements hidden on the map.
- **Same points** restricts both calculations to the 42,093 probes with all
  three times. Even here, coarsening ETOPO changed times more on average in
  each event. This does not make GEBCO more accurate. Both comparisons
  change the numerical spacing; the depths and connected paths also change.
- **Shown pixels** count visible samples out of 1,462,000 map positions per
  comparison. Each linked CSV accounts for the rest, including positions
  outside the projection. These are not geographic area percentages.

The earthquake stays at the [published coordinates](../travel-time-v1/fields.csv).
The calculation starts in the cell containing that point. In six cases the
center moves when the grid changes. For Ishigaki the center is about 1.5 km
from the source on the fine grid and 6.5 km away on the coarse grid. For Fox
Islands and Gisborne the centers coincide, yet differences remain. To isolate
the effect of starting position, a next experiment could vary only the way
the solver initializes the source on a fixed grid.

## What the lens can tell you

Choose **Travel times → Compare grids** in the local atlas. **Resolution**
groups ETOPO cells. **Grid products** switches to GEBCO. Compare snapshots at
the same elapsed time, or choose **Difference** to see the gap between full
travel times independent of playback. Pan the map under lens A to see which
estimate is later at that 20 km display cell. A coastal station can sit in a
cell with no estimate. The lens does not estimate an arrival at the gauge.

Both views retain the [original playback screen](../travel-time-v1/report.md):
ETOPO and GEBCO must both have connected open water and times within an hour.
The selected pair must also meet those conditions and both times must be
within 30 hours. GEBCO need not be within 30 hours in the Resolution view.
Gray can therefore hide a small difference if a different check failed.
The map favors agreement; it cannot show the full range of disagreement.

## Reproduce the eight comparisons

Follow the [Gisborne pilot](report.md) for the pinned inputs, projection,
solver, weighting and encoding. Its setup and two-file instructions describe
the original single event. For this expansion use a new RUN directory under
`data/interim/scale-v1/` and the same GRID_ROOT. Run from the repository root
and stop on the first failure.

```sh
set -e
uv run --no-sync python -m scripts.story.audit_grid_pairs --grid-root "$GRID_ROOT" --out "$RUN/input"
for id in us10006jbi usc000f40j usp0008mdk usp000d3ka usp000d3mb usp000dt25 usp000j3mq usp000jeag; do
  d="$RUN/$id"
  uv run --no-sync python -m scripts.story.build_grid_scale --event "$id" --grid-root "$GRID_ROOT" --out "$d/scale"
  uv run --no-sync python -m scripts.story.audit_grid_gaps --event "$id" --out "$d/product"
  uv run --no-sync python -m scripts.story.export_grid_pairs --event "$id" --grid-root "$GRID_ROOT" --scale "$d/scale" --out "$d/export"
  ref=artifacts/eda/story/grid-sensitivity-v1
  if [ "$id" != us10006jbi ]; then ref="$ref/$id"; fi
  cmp "$d/export/index.json" "$ref/index.json"
  cmp "$d/export/coverage.csv" "$ref/coverage.csv"
done
```

For the same-points column, use the pilot's fixed probe in each one-degree
stratum. With south-first arrays the row and column slices are `16::30` on
the 2′ grid and `5::10` on both 6′ grids. Retain the intersection of finite
times, then average each absolute difference in seconds with weights
proportional to the cosine of the stratum midpoint latitude. Divide by 60.

Two independent runs produced byte-identical files. Only matching
`<id>.scale.bin` and `<id>.product.bin` files belong under the ignored
`data/interim/scale-v1/approved/` directory. Restart the loopback development
server after staging. Keep the inputs and binaries out of public builds.
The other 41 animations use model progression or published contours, not
these paired time fields.
