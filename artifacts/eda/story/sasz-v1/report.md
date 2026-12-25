# Atico, Peru, 23 June 2001

**Source choice changes the offshore signal.** Neither reconstruction establishes
an arrival time. Both are local sensitivity tests, separate from the atlas
animation, the point-source study and published forecasts. Release remains withheld.

| Offshore site | Historical NOAA geometry | USGS finite fault |
|---|---:|---:|
| 75.5° W, 18.5° S | 23.53 cm | 20.79 cm |
| 75° W, 19° S | 26.92 cm | 35.60 cm |
| 76° W, 19° S | 0.40 cm | 4.92 cm |

These are the largest absolute sea-level changes sampled at one-minute intervals
from 0 to 24 minutes on ETOPO 2′. The two runs have different source clocks.
The values describe the sampled window only. See the [NOAA-based traces](sasz.csv)
and [USGS-based traces](../atico-pilot-v1/etopo2.csv).

## How the sources differ

[NOAA's event page](https://nctr.pmel.noaa.gov/peru_pmel.html) names three units.
The [historical forecast table](https://nctr.pmel.noaa.gov/Pdf/sim_reports/SIMNeahBayWA.pdf#page=15)
identifies the South American SASZ family. [Gica et al., Table B4](https://www.govinfo.gov/content/pkg/GOVPUB-C55-PURL-LPS99400/pdf/GOVPUB-C55-PURL-LPS99400.pdf#page=57)
places those units off Peru. Today's CS rows with the same numbers lie
north of the equator. We used the [historical coordinates](source.json),
100 × 50 km rectangles with the SIFT lower-edge midpoint and upper-edge
depth convention, rake 90°, and coefficients 5.70, 1.98 and 2.90 as metres
of slip. The simultaneous one-second ramp is our assumption. GeoClaw
does not reproduce the original MOST calculation. [Kahului contributed to
the fit](https://nctr.pmel.noaa.gov/Pdf/tang2984_low_res.pdf#page=22).

The [USGS rupture](../atico-pilot-v1/source.json) has 330 patches.
Its earliest patch lies about 318 km from the hypocentre. The patch at the
hypocentre starts 3.4 seconds later. We retained the delays and used a
symmetric quadratic rise. The sum of rounded patch moments exceeds the
header by 0.67%. There was no rescaling or alignment to the bulletin clock.
Both models use vertical Okada deformation. Local bottom motion can affect
the first 1 cm crossing. The reported forcing edge is on the padded grid,
about 0.5° beyond the solver boundary. It cannot rule out reflections.

## Numerical checks

Using the [same two-threshold and trace checks](../grid-review-v1/report.md),
two of three probes passed each SASZ comparison for [mesh spacing](sasz.json),
[relief product](sasz-product.json) and [time step](sasz-time.json). The third
never reached 1 cm. The [USGS run](../atico-pilot-v1/comparisons.json) passed
at one, two and two probes respectively. Probe 3 reached 5.08 cm at 4′
and 4.92 cm at 2′. The threshold result changes with spacing.

[Refining the USGS source](../atico-pilot-v1/refined/comparisons.json)
from 2 s to 0.5 s at the same reduced solver step preserved the 105 common
forcing frames and all sampled crossings. Peak magnitudes changed by at
most 1.10 mm. Probe 3 crossed both thresholds only at the final sample of
the reduced-step runs. Later behavior remains unknown.

## What the gauges can test

The [regional audit](../offshore-observations-v1/report.md) found no
independent observation at a saved probe. Separately, [CO-OPS receipts](../atico-hawaii-v1/receipt.json)
cover June 23–24, UTC, at Honolulu and Hilo. Each station supplied 480
six-minute levels and matching predictions in metres relative to MLLW.
Neither one-minute request returned data. The NTWC reports identify
places, with no station ID. The ports are outside the Peru model domain,
more than 13 hours after origin, and both reported station pixels are dry
or missing on both 2′ products. We did not move them offshore.

For each reported time (Honolulu 10:30 and Hilo 10:00 UTC on June 24),
we checked the preceding and following three hours, including the start
and excluding the end. All 30 preceding values per site passed. Only 9
and 4 following values respectively were free of [NOAA rate or level
flags](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html).
Such flags can accompany a real signal. The [screen](../atico-hawaii-v1/audit.json)
withholds the mean-centered RMS of measured minus predicted levels for
incomplete clean windows. This residual also contains non-tsunami effects.

## Reproduce locally

Use the [pinned solver and environment](../grid-review-v1/report.md) and a
fresh output location. Retain the two PDFs in data/raw/sasz-v1 and the
original USGS file at the path in its receipt. Set SOLVER to the pinned
xgeoclaw executable. Run the fixed-path writers only in a disposable copy
with their output folders absent. Keep sasz-v1/source.json and the original
station receipts and bytes. Run the regional audit before the Hawaii screen.

```sh
python -m scripts.story.sasz --solver "$SOLVER" --output /tmp/atico-sasz-replay
for phase in source etopo4 etopo2 gebco2 half compare; do
  python -m scripts.story.atico_wave "$phase" --solver "$SOLVER"
done
for phase in source run compare; do
  python -m scripts.story.atico_refined "$phase" --solver "$SOLVER"
done
python -m scripts.story.offshore_observations
python -m scripts.story.atico_hawaii
```
