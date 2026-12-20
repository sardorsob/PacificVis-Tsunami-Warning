# What the eight calculated maps show

For Ishigaki, both Shingū earthquakes, Big Lagoon, Fox Islands, Port-Vila,
Lata (8 February 2013) and Gisborne, the local atlas estimates how long a
long wave would take to travel from the catalog epicentre through open water.
**The colored area is not the observed extent of a tsunami.** It says nothing
about whether a wave was detectable, its height, inundation or warning time.

Each calculation starts at zero in the wet pixel containing the USGS point,
without relocation. A first-order spherical fast-marching solver uses
speed √(9.81 × depth in metres), a 6,371 km Earth radius and longitude wrap.
This is a point-source approximation, not a rupture or wave-generation model.
[NOAA explains the physical approximation and its limits](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/travel-time-maps).
The two depth products differ in age, filtering, coastlines, source pixel and
resolution. They do not span all uncertainty.

## Reading the animation

Every ten minutes through hour 30, amber means only one calculated time has
passed. Light blue means the later time fell in the last 50 minutes; darker
blue means both passed earlier. Dark water means neither yet. Gray means no
estimate shown, including disconnected water, missing data, coastal cells
or times over one hour apart. White land is a separate orientation layer.
Two times in the same ten-minute interval can appear together. The difference
is sensitivity to the grid, **not** a confidence interval.

[Native field receipts](fields.csv) cover 16 double-precision grids in seconds.
Each axis file contains increasing geographic pixel centers, wet and missing
masks. Unreachable and dry cells have positive infinity in the field. All
eight pairs reproduce the [prior diagnostics](../pacific-coverage-v1/models.md)
on 64,800 fixed probes before masking. No station records enter the calculation.

[Display receipts](pixels.csv) count pixel centers on the same 1,720 × 850
Equal Earth canvas as the atlas, centered at 160° W. Geographic axes are
treated as WGS84 for display; this does not establish a common vertical datum.
Sample the containing cell without interpolation. Of 897,316 common finite
pixels per event, 885,397 remain after removing wet cells adjoining dry
or missing cells in either grid (eight neighbors). The one-hour screen
leaves 877,646–882,452. The 30/60/120-minute columns measure sensitivity
to this display choice, not accuracy. Round each bound up to ten-minute
steps; PNG red and green encode earlier and later, 181 means beyond the
clock, 255 means masked. These are projected pixel counts, not coastline coverage.

## Checks against other calculations

[Eight NOAA controls](controls.csv) compare calculated minus published hours
in minutes, weighted by geodesic segment length (at most 5 km per piece).
The two development and six repeat cases are retrospective. On the common
display mask, 86.3–90.9% of the 1–30 h reference line length remains per
event. Mean absolute discrepancies by event range from 5.93–13.89 minutes
for GEBCO, 4.18–9.81 for ETOPO and 61.12–203.82 for a uniform 4,000 m
great-circle baseline. See also each method's own and paired coverage,
the early and late slices and 90th percentiles. We do not drop computed
times above 30 h from these comparisons. The screen favors concordant
regions; small averages cannot establish local accuracy, especially around
[northern Australia](../noaa-routing-v1/report.md).

[Source review](event-sources.csv) distinguishes published figures, station
reports and fault scenarios from native timing grids. [Shingū receipts](shingu.csv)
record two metadata matches but no usable file through the public paths tested.
A separate [Gisborne GeoClaw experiment](gisborne-pilot.md) tests numerical
sensitivity and is not the source of that event's animation.

## Reproduce locally

Use the pinned [GEBCO 2025 6′](../bathymetry-refinement-v1/protocol.md) and
[ETOPO2v2c 2′](../noaa-routing-v1/protocol.md) files under GRID_ROOT. See
those protocols for providers, terms, hashes and coordinate assumptions.
SOURCE holds the local demo index and native NOAA contour archive.
Use fresh outputs; the native fields require about 4 GiB. From the repo root:

```sh
uv run --no-sync python -m scripts.story.retain_travel --grid-root "$GRID_ROOT"
uv run --no-sync python -m scripts.story.travel_pixels
uv run --no-sync python -m scripts.story.check_travel_controls --source-root "$SOURCE" --grid-root "$GRID_ROOT" --output "$OUT/controls.csv"
cmp data/interim/travel-time-v1/fields.csv artifacts/eda/story/travel-time-v1/fields.csv
cmp data/interim/travel-time-v1/ten-minute/pixels.csv artifacts/eda/story/travel-time-v1/pixels.csv
```

Only matching images are eligible for the [loopback preview](../../../../app/src/demos/README.md#build-and-open-locally).
A mismatch calls for investigation, not replacement of the reviewed hashes.
No public release or operational use.
