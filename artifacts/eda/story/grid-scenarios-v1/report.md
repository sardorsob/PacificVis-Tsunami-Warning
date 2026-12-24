# How much does the starting point matter?

In 29 earthquakes, moving the modeled start one ocean cell north changed
travel times less on average than changing the depth grid. All 29 showed
the same ordering. This compares three specific changes to a model, not
predictions against real arrivals.

| Change from the ETOPO2v2c 2′ reference | Median of 29 event means |
| --- | ---: |
| Group nine ETOPO cells into one 6′ cell | 9.47 min |
| Switch to GEBCO 2025 at 6′ | 7.63 min |
| Move the start one 2′ cell north on ETOPO | 0.24 min (15 s) |

[Matched results](matched.csv) use the same 42,093 geographic probes per
event for all three contrasts. Each event mean is the area-weighted mean
absolute change over those probes. Each event counts once in the median.
The ordering does not necessarily hold at a particular point. Changing
products changes both relief and spacing. Coarsening changes depth, cell
centers, the numerical grid and which channels remain open. Neither contrast
isolates a single cause or tells us which map is right.

## What to try in the local atlas

In **Map**, open **Compare grids**. For these 32 events it pauses the
original view and opens **Difference**. A snapshot starts at one hour on
its own clock. **Exit grids** or Escape returns to the original map.

- **Puerto El Triunfo, El Salvador (2012)**: switch from Grid products
  to Resolution. The matched means are 11.97 and 13.47 minutes; inspect
  individual locations with lens A to see how much the gap varies.
- **Nemuro, Japan (2004)**: choose Starting cell. The reference cell is
  25 m deep; its northern neighbor is only 3 m deep in this grid. The
  north start gives a later time at every displayed valid point. Its
  matched mean change of 3.93 minutes is unusually large. Treat the
  shallow start as a limitation, not as evidence of a real delay.
- **Aitape, Papua New Guinea (2002)**: Grid products and Starting cell
  work. Resolution stays disabled because only three of the nine cells
  in the source block are wet. The 1998 Aitape event is a separate hold.

For Starting cell, color shows **earlier or later**, not magnitude.
The sign uses unrounded times. In 26 of the 32 events every visible
valid starting-cell difference was under a minute. A large patch of color
can represent a change of only seconds. For the other two comparisons,
color shows absolute minutes. Gray is withheld, not zero.

## Coverage and limits

The batch covers eight events with NOAA contours and 24 with IH-Tsusy
playback. All 32 support the product and north comparisons. Besides Aitape,
Lakatoro (1999, 7/9 wet) and Maule (2010, 6/9 wet) lack an all-water
coarse starting cell. No starting point was moved to make it qualify.
That gives 93 pairs here and [16 in the previous eight events](../grid-sensitivity-v1/eight-events.md).
The nine other animations stay unchanged: four native-source conflicts,
four complex sequences and the 1998 Aitape source question. They have no
new paired estimate.

Use the [coverage table](coverage.csv) for all 96 decisions, including
three explicit holds. Its means use all finite probes for each pair, not
the stricter four-field intersection above. Over the full available sets,
the median event means are 8.22 min (products, 32), 9.47 min (resolution,
29) and 0.25 min (start, 32). These are not display-pixel averages.
The [field table](fields.csv) records the 125 source cells, negative
seafloor elevations in meters and hashes. The input product for coarsened
ETOPO is the original ETOPO file, not a separate measured product.

Each calculation starts at zero in the cell containing the USGS catalog
epicentre, or one ETOPO row north (3.706 km between centers), with no
change to the origin time. This is a hypothetical point source, not a
location correction, a rupture model or a probability distribution.
A single direction cannot bound source uncertainty. The event's published
contours, simulation percentages and station times do not enter the solver.
This cannot estimate warning lead time, wave height or observed onset.

## Methods and reproduction

The [solver](../../../../analysis/story/fast_marching.py) uses long-wave
speed √(9.81 × depth in meters), a spherical Earth of radius 6,371 km
and periodic longitude. Only all-wet 3×3 blocks receive area-weighted
coarse depths. Probes sample 64,800 one-degree strata at +0.55° from
their southwest corner, weighted by spherical stratum area, without
the display horizon or agreement filters.

The map samples 20 km Equal Earth cells. Both native products must have
connected open water, no dry or missing neighbor and a gap of at most
60 minutes. The selected pair must also be open, within 60 minutes of
each other and each within 30 hours. The horizon applies only to the
selected pair. Screening favors agreement. Times round up to seconds
after classification; masked cells contain no numerical estimates.

From the repository root, set GRID_ROOT to the directory containing
the pinned NOAA ETOPO2v2c archive under data/raw/etopo and the GEBCO
2025 6′ grid under data/raw/gebco. Use a fresh run directory:

```sh
run=data/interim/grid-scenarios-v1/recheck
ref=artifacts/eda/story/grid-scenarios-v1
for id in $(uv run --no-sync python -c 'from scripts.story.grid_scenarios import candidates; print(*sorted(candidates()))'); do
  uv run --no-sync python -m scripts.story.grid_scenarios --event "$id" --grid-root "$GRID_ROOT" --out "$run/$id" || exit 1
done
uv run --no-sync python -m scripts.story.collect_grid_scenarios --run "$run"
for f in coverage.csv fields.csv matched.csv index.json; do
  cmp "$run/summary/$f" "$ref/$f" || exit 1
done
```

All 125 arrays matched a second run of the same solver using separately
computed source indices. A separate readback checked all 135,966,000
records against native times, depths, masks and sign flags. These checks
establish computational consistency, not independent physical validation.
For local inspection only, stage the exact binary names and hashes listed
in [the approved index](index.json) under data/interim/scale-v1/approved
and restart the samples server on loopback. Never place them in a public
directory. No release or redistribution is implied.
