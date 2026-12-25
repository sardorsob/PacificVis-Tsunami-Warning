# Offshore waves at Haida Gwaii, Tocopilla and Hojancha
See the [recovered pressure comparison](../regional-qc-v1/report.md) for
four matched instruments and the limits on interpreting their records.

[All 49 events](events.csv) now offer a local comparison. Forty have at
least one standard grid pair (154 of 196 pairs overall), two isolate components
and four isolate individual earthquakes. The remaining three compare how
the same hypothetical seabed motion propagates over two depth grids.
They add no standard travel-time pairs or validated arrivals.

Choose **Compare regional waves** in local playback. Select a five-minute
snapshot and inspect an offshore cell. Difference shows GEBCO minus ETOPO
in centimetres. The colours saturate at ±5 cm for the individual surfaces
and ±1 cm for differences. Read the cell value for larger amplitudes.
Time starts with imposed motion, without synchronization to an observed
origin. The original animations, published contours and station reports
remain separate. Do not use these scenarios for warnings or inundation.

| Scenario | Model minutes shown | Comparable cells / map cells | Flagged cell snapshots / comparable snapshots |
| --- | ---: | ---: | ---: |
| Haida Gwaii | 5–90 | 20,416 / 24,300 | 222,761 / 367,488 |
| Tocopilla | 5–60 | 7,466 / 9,000 | 55,179 / 89,592 |
| Hojancha | 5–45 | 6,482 / 9,450 | 39,083 / 58,338 |

## What survives the checks

GeoClaw 5.14.0 integrates ETOPO2v2c and [filtered GEBCO 2025](../fine-relief-v1/tiles.json)
2′ inputs onto the same 4′ mesh. Each pair shares [candidate SIFT rectangles](../sift-pilot-v1/inputs.json)
and simultaneous one-second linear vertical motion from Okada displacements.
The run JSON files record geometry and slip. This is a scenario assumption,
without a new inversion or a reconstruction of the historical NOAA forecast.

Each of the four 4′ runs must keep the cell at least 100 m deep at every
snapshot, with all eight neighbours wet. Across the full solver domain a
path of edge-sharing wet cells must connect it to the first offshore Pacific
probe. That last check excluded 666 Caribbean cells at Hojancha.
The [map boundary screen](index.json) compares minimum spherical distance
to the domain edges with duration times maximum initial linear shallow-water
speed. Haida Gwaii clears the screen by only about 24 km. This screen cannot
rule out boundary effects.

Two repeats halve target CFL from 0.75 to 0.375 and the maximum step during
motion from 0.2 to 0.1 s. The default mask flags differences that change sign
or reach zero, or whose magnitude is at most the sum of both absolute changes
under shorter steps plus 0.01 cm. **61.5% of comparable cell snapshots are
flagged.** Unflagged differences can still depend on source and mesh.
The fifth run uses ETOPO on a 6′ mesh for probe checks only. No pixel-level
convergence or uncertainty bound follows from that test.

## Observational limits

The [Haida DART audit](../haida-dart-v1/report.md) found complete minute
slots but unresolved sampling and independence questions. At the deployment
position of 46404, model probe p4 reaches about 2.10 cm and 2.07 cm in
absolute value on the two 4′ grids and 1.80 cm on 6′ ETOPO over minutes
0–89. The marker selects the surrounding map cell. Its five-minute snapshots
can differ from the interpolated probe. Neither represents a buoy observation.
[NOAA used 46419](https://nctr.pmel.noaa.gov/queencharlotte20121027/) to fit
the source. [Hojancha's 43413](https://nctr.pmel.noaa.gov/costarica20120905/)
was also used in fitting and is outside this domain. At
[Tocopilla](https://nctr.pmel.noaa.gov/chile20071114.html), three candidate
32401 positions remain separate pending deployment and source-use checks.
No observed onset or model accuracy score is assigned.

## Reproduce locally

Use the pinned solver executable in SOLVER, the archived catalogue and relief
inputs, and a fresh output tree. Run from the repository root with the
project environment active. The solver refuses to overwrite existing cases.

```sh
for case in haida tocopilla hojancha; do
  for variant in baseline product time product-time mesh; do
    python -m scripts.story.regional_wave --solver "$SOLVER" "$case" "$variant"
  done
done
python -m scripts.story.regional_export
python -m scripts.story.regional_review --out /tmp/regional-review
```

Compare the generated index in data/interim/regional-wave-v1/paired with
the [reviewed index](index.json) and the output with [audit.json](audit.json)
and [events.csv](events.csv). With existing runs, use a fresh export directory
via --out and pass that path to regional_review via --folder. Model files
and deployment records remain local pending redistribution review.
