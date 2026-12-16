# Where finer bathymetry helped, and where it didn't

**A different solver made the largest difference.** Across six historical events, mean absolute disagreement with published NOAA time contours fell from **40.2 to 15.3 minutes** when replacing 10′ eight-direction routing (D8) with 6′ fast marching. Switching solvers alone at 10′ brought it to 18.1 minutes. Near northern Australia the same change from 10′ D8 to 6′ fast marching left some 30-hour contours **more than seven hours early**.

These are differences between two calculations, not errors against measured arrivals. Keep the new solver for historical research, not as a substitute for published wave layers or a source of warning times.

## All available hours, 1–30

Each row uses only the same contour segments across all four runs, weighted by length. Cells show mean absolute differences in minutes. The last row weights each event equally. [Full event results](evaluation/event-summary.csv) · [Hourly results](evaluation/event-hour.csv) · [Source offsets](evaluation/sources.csv)

| Event | Length retained | D8 10′ | Fast 10′ | D8 6′ | Fast 6′ |
|---|---:|---:|---:|---:|---:|
| Peru 2007 | 97.34% | 45.9 | 11.2 | 42.4 | 7.7 |
| Samoa 2009 | 97.09% | 32.0 | 21.3 | 30.6 | 18.3 |
| Maule 2010 | 97.42% | 42.2 | 14.6 | 46.1 | 15.8 |
| Tōhoku 2011 | 97.23% | 44.8 | 23.3 | 42.4 | 17.2 |
| Santa Cruz 2013 | 97.03% | 34.7 | 25.8 | 33.0 | 21.6 |
| Illapel 2015 | 97.27% | 41.5 | 12.8 | 42.2 | 11.1 |
| Mean | 97.23% | 40.2 | 18.1 | 39.4 | 15.3 |

- Mean signed difference fell from +30.1 to +3.0 minutes. Opposing differences can cancel. The mean of the six event-specific 90th percentiles of absolute difference fell from 68.5 to 23.2 minutes.
- On identical samples, switching to fast marching changed mean absolute difference by −22.06 minutes at 10′ and −24.15 at 6′. Refining the grid changed it by −0.76 minutes with D8 and −2.85 with fast marching. The difference of those paired changes was −2.09 minutes. Refining fast marching made Maule worse by 1.28 minutes. Finer relief alone is not a guarantee.
- Each original 10′ D8 result was reproduced on its own support. Unlike the [earlier five-method comparison](../coverage-expansion-v1/report.md), this comparison does not require a wet 20′ source. Maule is now included. The two [Kuril development checks](debug/event-summary.csv) averaged 32.5 versus 15.5 minutes and are outside these six.

## Northern Australia at hour 30

[Regional results](evaluation/regional-30h.csv) show the discrepancy on the original NOAA lines between 130–150° E and 20–10° S. All four calculations share the indicated samples. Values are mean absolute differences in minutes, except the final signed column. Negative means calculated earlier.

| Event | Midpoints | km used / available | D8 10′ | Fast 10′ | D8 6′ | Fast 6′ | Fast 6′ signed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Peru | 187/193 | 817.6/843.2 | 75.0 | 56.2 | 69.8 | 56.8 | −42.7 |
| Samoa | 146/155 | 629.3/668.5 | 448.0 | 429.9 | 456.8 | 455.7 | −455.7 |
| Maule | 158/158 | 693.4/693.4 | 104.1 | 90.1 | 106.3 | 95.5 | −87.6 |
| Tōhoku | 74/81 | 317.8/335.7 | 384.7 | 374.6 | 402.8 | 406.9 | −406.9 |
| Santa Cruz | 99/106 | 421.7/446.7 | 605.4 | 577.2 | 618.1 | 609.6 | −609.6 |
| Illapel | 155/159 | 687.7/706.1 | 110.1 | 86.5 | 107.3 | 86.6 | −77.0 |

At this hour in this region, fast marching at 6′ performed worse than at 10′ for all six events (285.2 vs 269.1 minutes on average). The area was selected after seeing the original discrepancies. It is not a representative sample of the whole Pacific or evidence of failure at a particular tide gauge.

### Is Torres Strait simply closed on the finer grid?

No. Both [fixed boxes](torres-strait.csv) yielded the same west-to-east crossing results. The deepest threshold still allowing a connected path was 10, 9 and 13 metres on the 10′, 6′ and 1′ grids. Fast marching took 7.47, 7.38 and 7.20 hours respectively. At 1′, the containing pixel centers were 1.30 km from the specified endpoints. Average 1′ blocks agreed with the 6′ wet/dry sign in 99.69% of the reference tile; this is an orientation check, not an independent depth survey.

The artificial crossing changed by about 16 minutes from 10′ to 1′. This cannot establish which routes the modeled fronts took. Source timing, contour construction, differences in coastal masks and shallow-water travel remain open questions.

## Reproduce

Follow the [protocol and grid links](protocol.md). Use the locked project Python environment with JPEG 2000 support and set SOURCE to the checkout with the original raw and processed NOAA inputs. Choose new output locations. The scripts verify hashes and require 10′ D8 parity before writing the global comparisons.

```sh
python -m scripts.story.audit_torres_strait --source-root . --output torres-replay.csv
python -m scripts.story.benchmark_refinement --source-root "$SOURCE" --group debug --output-dir debug-replay
python -m scripts.story.benchmark_refinement --source-root "$SOURCE" --group evaluation --output-dir evaluation-replay
```

The regional table and both benchmark directories reproduced byte for byte on a second run. [Development manifest](debug/manifest.json) · [Evaluation manifest](evaluation/manifest.json)
