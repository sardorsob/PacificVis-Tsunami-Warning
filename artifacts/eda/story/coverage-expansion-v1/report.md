# How closely do calculated fronts follow the published maps?

**Water depth helped, but the remaining discrepancies are too large for an unlabeled replacement.** On five comparable events, the 10-arcminute calculation differed from published NOAA time contours by 39.4 minutes on average. Assigning a uniform depth on the same wet grid gave 115.6 minutes. These differences compare two calculations, not either calculation against observed arrivals.

## Six fixed evaluation events

The [protocol](protocol.md) defines the experiment. Each number below is an absolute time difference in minutes, weighted by the length of the original contour segments sampled at hours 1–30. Within each event every method uses the same locations. The final row weights the five comparable events equally.

| Event | Length compared | Depth 10′ | Depth 20′ | Uniform 10′ | Uniform 20′ | Direct ruler |
|---|---:|---:|---:|---:|---:|---:|
| Peru 2007 | 95.74% | 45.7 | 50.7 | 63.9 | 63.8 | 64.9 |
| Samoa 2009 | 95.20% | 31.6 | 34.7 | 126.0 | 126.6 | 126.7 |
| Maule 2010 | 0% | — | — | — | — | — |
| Tōhoku 2011 | 95.06% | 44.3 | 49.4 | 188.2 | 187.1 | 220.7 |
| Santa Cruz 2013 | 95.26% | 34.3 | 39.0 | 133.7 | 133.5 | 134.1 |
| Illapel 2015 | 95.56% | 41.3 | 44.3 | 66.1 | 65.8 | 67.9 |
| Mean, five events | | **39.4** | 43.6 | 115.6 | 115.3 | 122.9 |

Maule’s catalog point falls in a dry cell at 20′. We left the source in place. On **10′ support only**, variable depth differed by 42.2 minutes over 97.8% of the line length. That separate result is not in the five-method mean. The two earlier Kuril development checks (32.0 and 32.2 minutes at 10′) are also excluded.

## Where it breaks down

- The 10′ calculation was later on average in each comparable event. Its mean signed difference was +28.15 minutes. The finer grid also changes the smoothing of islands and coastlines. This comparison does not demonstrate numerical convergence.
- On the near-land subset, the mean absolute difference rose to **54.6 minutes**, and only 74.8–76.7% of the classified contour length was comparable. Adjacency to dry pixels does not represent a harbor gauge.
- Moving the source one 10′ cell north changed the fine-grid times by 1.4 minutes on average. That single direction does not bound uncertainty in rupture geometry or source placement.
- Averaging the five event-specific hourly differences gives 3.3 minutes at hour 1, 14.0 at hour 5, 27.1 at hour 10, 68.1 at hour 20 and 233.4 at hour 30. The sampled parts of the ocean change with time. The last figure gives the short surviving Samoa and Santa Cruz contours the same event weight as longer lines; it is not a constant rate of error growth.

### Follow-up prompted by the 30-hour differences

The two largest 30-hour discrepancies were Samoa (365.5 minutes) and Santa Cruz (543.3). I grouped their comparable midpoints into [10° geographic bins](late-regions.csv) after seeing the results, without changing the calculation. Cells between 130–150° E and 20–10° S account for 96.9% and 98.9% of the respective length-weighted absolute differences at this hour. The calculation ran early there. Those two bins include 553 of 703 km and 406 of 458 km compared, respectively. This locates a discrepancy, not its cause. The bins were selected retrospectively.

**Next test:** check the wet connections and coarse smoothing around northern Australia against higher-resolution bathymetry, then test a less directionally biased numerical method. Recheck the published source time and contour construction. Preserve the current benchmark as the baseline; these events cannot serve as a fresh blind test after the follow-up. Keep modeled fronts distinct from observed records and out of the atlas.

## Reproduction and related checks

Read the [source and comparison protocol](protocol.md) first. Both relief grids are required in the current checkout; the archived raw and normalized contour files must be present under the primary checkout. From the repository root with project Python and SOURCE set to that primary path, choose a new output directory for each command.

```sh
python -m scripts.story.benchmark_bathymetry --source-root "$SOURCE" --group debug --output-dir debug-replay
python -m scripts.story.benchmark_bathymetry --source-root "$SOURCE" --group evaluation --output-dir evaluation-replay
python -m scripts.story.inspect_late_contours --source-root "$SOURCE" --output late-replay.csv
```

The last command checks against the committed evaluation table. Both group runs produced byte-identical outputs on replay in the recorded environment. Source references and hashes: [debug](debug/manifest.json), [evaluation](evaluation/manifest.json), [origin offsets](evaluation/sources.csv). See the [event totals](evaluation/event-summary.csv) and [hourly results](evaluation/event-hour.csv) for all methods and unsupported lengths. For the separate recovery work see [Haida Gwaii](haida.md), [Wake Island](wake.md) and [station identity](stations.md).
