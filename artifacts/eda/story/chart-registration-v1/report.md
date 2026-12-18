# Can the historic travel-time charts be registered?

**The printed grids can be registered; the images are not substitutes for
native wavefronts.** All five charts fit a spherical Mercator coordinate
mapping to within half a pixel at the held-out grid ticks. All five plotted
epicenters match their printed coordinates to within 0.57 pixels. Sparse
tests on two published controls still find local differences between the
image and the native lines. No contours were digitized into a layer, and
no viewer asset changed.

## Registration and source checks

We compared three historical NOAA/NWS JPEGs with two published contour
controls. At the original 900-pixel image width, we fitted an affine pixel
axis against longitude east in 0–360° and against spherical
Mercator latitude, `asinh(tan(latitude in radians))`. We used
120°, 180°, 240° and 300° E and latitudes −60°, 0° and 60° for fitting.
Separate ticks at 150°, 210°, 270° E and latitudes ±30° checked the fit.
The maximum held-out absolute differences are 0.30 px horizontally and
0.47 px vertically across the charts. A linear latitude mapping misses
the held-out latitudes by 26.0–26.3 px. This supports the pixel mapping,
not a claim about the original map's geodetic datum or projection settings.

We measured each earthquake star as the centroid of the unique connected
yellow component larger than 60 pixels in the map interior, with the inset
legend excluded. The RGB thresholds were R > 200, G > 195 and B < 170,
with four-neighbor connectivity. The five components contained 202–210
pixels each. This check is independent of the tick fit and of the printed
or catalog locations. Its distance from the projected printed epicenter
tests whether the symbol agrees with its own footer.

| Chart (NOAA/NWS) | Star mismatch | Printed minus catalog UTC | Printed vs. catalog location | Disposition |
|---|---:|---:|---:|---|
| [Chiniak](https://www.tsunami.gov/previous.events/1-23-2018_Kodiak/Images/ttvup3054t-03.jpg) | 0.56 px | +0.110 s | 4.1 km | Fits its own footer; seek the native product and confirm its model source. |
| [Sulangan](https://www.tsunami.gov/previous.events/08-31-12/Images/ttvum9me7e-02.jpg) | 0.35 px | +2.620 s | 51.4 km | Its source is appreciably different from the catalog. Keep clocks and coordinates separate. |
| [Haida Gwaii](https://www.tsunami.gov/previous.events/10-28-12/Images/ttvumcl1uw-03.jpg) | 0.09 px | +1.180 s | 18.4 km | Seek the original time field with its documented source. |
| [Illapel](https://www.tsunami.gov/previous.events/09-16-2015-Chile%28M8.3%29/Images/ttvunuskyv.jpg) | 0.42 px | −1.860 s | 7.2 km | Published control. |
| [Tōhoku](https://www.tsunami.gov/previous.events/03-11-11_Honshu/Images/HonshuTT.jpg) | 0.45 px | −1.120 s | 2.8 km | Published control. |

The west coordinates follow the printed hemisphere and map convention
even where the chart also prints a minus sign. Catalog positions are from
the served historical atlas. The location column is a spherical
great-circle distance between the two reported coordinates; it is not the
star mismatch. No external surveyed coastline tie was used.

## Do the lines agree between products?

For each control, manually follow five labelled bold curves to one
visible pixel per hour. Picks avoid text where possible and were placed
without consulting the native coordinates. An independent visual check
found the line associations plausible, and every pick was within 0.5 px
of a near-white image pixel (each RGB channel > 200, spread < 28).
Brightness is a check on placement, not proof of contour identity.
Project the archived NCEI
[Illapel layer 19](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer/19)
and [Tōhoku layer 17](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer/17)
line vertices into the chart pixel frame, retaining part breaks and not
joining across the chart's excluded Greenwich seam. For each pick,
measure Euclidean pixel distance to the nearest segment carrying the same
`HOURS` value.

- Illapel: **0.32–2.12 px** at 3, 6, 9, 12 and 18 h.
- Tōhoku: **0.05–12.99 px** at the same hours. The 3 h pick differs by
  12.99 px, and the 18 h pick by 4.93 px.

These are point-to-line distances at ten manually selected locations,
not clearance tolerances, a timing-error measure or an all-line match.
The largest Tōhoku discrepancy exceeds the measured registration error;
sampling, manual labelling and differences between product origins or
processing have not been separated. The chart omits or interrupts lines
under text, around land, and beyond the frame. Do not interpolate those
gaps, read color as wave amplitude, or assume the printed source proves
which version drove the contours. Before further extraction, confirm each
model source and reuse terms, and compare denser independent points and
crossings on both controls. Keeping
the current published-only layer policy does not depend on resolving these
research blockers.

## Reproduce

[Registration checks](registration.csv) and [control picks](control-picks.csv)
pin the input hashes. Target JPEG access and reuse status are documented in
the [archive receipts](../contour-coverage/2026-12-16__1704__contour-coverage__84125d5/static-map-receipts.csv).
Both control JPEGs were retrieved from the links above on 16 December 2026;
reuse was not reviewed. The control linework is the existing NCEI archive
snapshot, not a fresh export. With the pinned raw files present, run:

```sh
python -m scripts.story.check_chart_registration \
  --image-root data/raw/ntwc \
  --native-root /path/to/primary/data/raw/ncei \
  --output /tmp/chart-registration-recheck
```

Use a new output directory and the project's Python environment. No
recovered linework, observations or operational warning products are emitted.
