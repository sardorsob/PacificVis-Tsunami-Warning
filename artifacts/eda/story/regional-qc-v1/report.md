# How well do offshore simulations match recorded pressure?

Four recovered instruments provide **retrospective checks at matched
positions**. None establishes a validated tsunami arrival. All four fixed
ETOPO 4′ runs improved root mean square error over zero anomaly in the
specified window. They also missed the largest pressure excursions in
timing, sign and amplitude. No event was added to standard travel-time
coverage. The atlas retains the original three regional maps.

| Event and station | Window in minutes | Samples | Zero RMSE | ETOPO 4′ RMSE | Reduction | Recorded / modeled signed extreme |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Haida Gwaii 46404 | 89 | 356 | 0.01857 | 0.01591 | 14.3% | −0.1004 / +0.0211 |
| Haida Gwaii 46407 | 119 | 476 | 0.02571 | 0.02385 | 7.2% | −0.1982 / +0.0228 |
| Tocopilla 32412 | 149 | 596 | 0.01129 | 0.01067 | 5.5% | −0.0926 / +0.0091 |
| Hojancha 32411 | 99 | 396 | 0.00641 | 0.00629 | 1.8% | −0.0371 / +0.0103 |

Pressure is in decibars. Each extreme keeps the sign of the largest absolute
value in its own series. At 46404 the observed minimum occurred 291.18 s
after the earthquake and the modeled maximum at 4,746.18 s. Neither time
is an onset pick. Raw pressure can include other disturbances. The tide
model and baseline subtraction do not isolate a tsunami.

## Match and controls

The [audit](audit.json) includes deployment IDs, source links, checksums,
time windows, observed and modeled extremes, errors and prior-day controls.
The NOAA [historical inventory](https://www.ngdc.noaa.gov/hazard/json/dart_inventory.json)
puts ten deployments inside the three original solver rectangles on the
relevant dates. Only 46404 and 46419 fall in the displayed map windows.

Use the 46404 p4 series from the [original regional model](../regional-wave-v1/report.md).
For the other sites the [separate runs](../regional-probes-v1/) widen the
domain, extend the clock and place p4 at the historical recorder. The source
rectangles and slips remain fixed. Each has a 4′ ETOPO and GEBCO pair,
two smaller-time-step runs and a 6′ ETOPO check. The inputs use 2′ relief.
The minimum spherical distance from each instrument to a domain edge
exceeds the initial maximum shallow-water speed times duration. Residual
boundary effects and finite mesh errors remain possible.

Each recovered series has all 240 quarter-minute slots before origin over
one hour and all 960 in the next four hours. Check the QC pressure minus
the harmonic tide against the provider residual. Subtract the median residual
in the preceding hour. Use complete 15-second slots from the fractional USGS
origin up to, excluding, the final one-minute model timestamp. Interpolate
the model linearly at these times, with no phase or amplitude fit. Approximate
pressure in dbar by elevation in metres × 1,025 kg/m³ × 9.81 m/s² ÷ 10,000.
This neglects dynamic and density effects. The model starts simultaneous
motion at the assumed origin. No model values are extrapolated.

Repeat with 30 and 120 minutes of pre-event data and with all five model
variants. Across those 15 combinations per site, relative reductions in
RMSE span 12.75–14.76% at 46404, 6.03–7.26% at 46407, 4.94–5.50% at
32412 and −0.05–3.64% at 32411. At 32411 the GEBCO run with the 30-minute
baseline performed slightly worse than zero. These ranges describe settings,
without confidence bounds or a preferred bathymetry product.

As a check on incidental agreement, repeat the same ETOPO 4′ trace against
the same UTC window on each of the 14 preceding days with a one-hour
baseline. The model beat zero on one of 14 days each at 46404, 46407 and
32411, and four of 12 complete days at 32412. The 32412 deployment did
not provide two complete earlier windows. These controls may include other
disturbances. They do not establish significance or a false-alarm rate.
The 1,824 event samples share just four instruments and three earthquakes.

## Independence and instrument limits

- [Haida Gwaii](https://nctr.pmel.noaa.gov/queencharlotte20121027/) names
  46419 as the fitted station. Exclude it. Neither 46404 nor 46407 is named
  there as a fit input. No comprehensive tuning history is available.
  The 46404 clock agreed with GPS before deployment. Recorder failure in
  November 2013 prevented post-recovery checks. For 46407 the clock read
  six seconds ahead of GPS at recovery.
- [Tocopilla](https://nctr.pmel.noaa.gov/chile20071114.html) used a DART
  inversion without a confirmed station list. Treat 32412 as exploratory.
  Its first month includes a documented trend and the recovery clock read
  23 seconds slow. It is a different instrument from [32401](../tocopilla-long-v1/report.md).
  The NOAA [processed](https://www.ngdc.noaa.gov/thredds/catalog/dart_bpr/processed/32401/catalog.html)
  and [raw](https://www.ngdc.noaa.gov/thredds/catalog/dart_bpr/rawdata/32401/catalog.html)
  catalogs checked for 32401 list a deployment beginning in 2011, too late for 2007.
- [Hojancha](https://nctr.pmel.noaa.gov/costarica20120905/) used 43413 for
  fitting. Exclude it. At 32411 real-time transmission failed in May 2012,
  yet recovered pressure covers the September event. The recovery clock
  read five seconds slow. The recovered data cannot show real-time availability.

Recovery readings alone do not establish event-time drift. No retrospective
clock adjustment was applied. Ask PMEL for the exact fit and tuning rosters
and source versions, and NCEI or the Chilean operator for the 2007 32401
deployment log. Ask about recorder clock corrections if sub-minute timing
is needed. The [reuse review](../../../../docs/data/regional-reuse.md)
lists separate publication conditions.

## Reproduce

Credit National Oceanic and Atmospheric Administration (2005),
[Deep-Ocean Assessment and Reporting of Tsunamis](https://doi.org/10.7289/V5F18WNS),
NOAA NCEI, accessed 24 December 2026. Use the pressure source and metadata
URLs in the audit under inputs → pressure. Save each compressed file under
its listed filename and the corresponding attributes as STATION.das in
`data/raw/regional-qc-v1`. Keep these files unchanged. Start with the
[regional inputs and solver](../regional-wave-v1/report.md). Run the first
loop only when recreating missing probe outputs in a fresh tree.

```sh
for case in haida tocopilla hojancha; do
  for variant in baseline product time product-time mesh; do
    python -m scripts.story.regional_wave --station --solver "$SOLVER" "$case" "$variant"
  done
done
python -m scripts.story.regional_qc --out /tmp/regional-qc
cmp /tmp/regional-qc/audit.json artifacts/eda/story/regional-qc-v1/audit.json
python -m pytest -q tests/story/test_regional_qc.py
```
