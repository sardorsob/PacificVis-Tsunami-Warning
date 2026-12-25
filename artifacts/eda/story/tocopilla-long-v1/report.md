# Tocopilla and DART 32401
See the [recovered pressure comparison](../regional-qc-v1/report.md) for
four matched instruments and the limits on interpreting their records.

**The extended simulation reaches a sampled absolute change of 1 cm after
40–41 minutes at three candidate positions.** The [NCEI report](https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/runups?tsunamiEventId=3293&typeMeasurementId=2&typeMeasurementId=3&itemsPerPage=200&page=1)
lists a 40-minute duration on its own clock. The similar numbers do not
validate the forecast. The recorder location, independence from the fitted
source and equivalence of onset definitions remain unresolved.

| Probe | Latitude, longitude | Source | ETOPO 4′ | ETOPO 2′ | GEBCO 2′ | ETOPO 2′ smaller step |
|---|---|---|---:|---:|---:|---:|
| p4 | 19.547° S, 74.813° W | NCEI D32401 BPR report | 41 | 41 | 41 | 40 |
| p5 | 19.708° S, 74.820° W | [Archived station header](https://web.archive.org/web/20161223064646id_/http://www.tsunami.gov/previous.events/11-14-07-Chile/32401_R_2007.318) | 40 | 40 | 40 | 40 |
| p6 | 19.580° S, 74.810° W | [NOAA network report, Table 6](https://www.pmel.noaa.gov/pubs/PDF/spil3192/spil3192_sec6.pdf#page=32) | 40 | 40 | 40 | 40 |

Times are minutes since model start. Table 6 gives rounded coordinates,
4,881 m depth and a record starting in March 2005. It does not fix the
seafloor position on 14 November 2007. The first two positions differ by
17.9 km. The [NOAA inventory](https://www.ngdc.noaa.gov/hazard/json/dart_inventory.json)
has no 32401 group among its 368 Pacific deployments. Absence from that
inventory does not establish that a record is private.

## What changed in the model

The [original pilot](../grid-review-v1/report.md) stopped reporting at
24 minutes. We enlarged the domain to 88–58° W, 33–8° S and ran 3,660 s,
sampling 0–3,600 s at one-minute intervals. All 300 overlapping samples
at p1–p3 match the earlier CSVs to stored precision. The minimum probe
boundary distance screen is 1,212 km, above the largest initial-depth
wave-speed distance of 1,030 km. It cannot exclude reflected energy.

The source remains a hypothetical vertical Okada deformation using candidate
CS Z73, 1.65 m slip and a simultaneous one-second ramp. The exact vintage
and original fitting records are unconfirmed. [NOAA describes a DART inversion](https://nctr.pmel.noaa.gov/chile20071114.html).
We did not tune the source, shift clocks or fit to an observed peak.

All nine candidate comparisons retain caution. None reaches 5 cm.
[Changing relief](tocopilla-long-product.json) gives maximum absolute
trace differences of 20.24–20.37% of the ETOPO 2′ peak, above the 20%
criterion. See the [mesh](tocopilla-long.json) and [time-step](tocopilla-long-time.json)
controls. Sampled peaks across the three sites and four runs span 1.81–2.15 cm.
A threshold crossing depends on the threshold, model and one-minute sampling.

## Observation checks

The [annual NOAA telemetry](../regional-dart-v1/windows.json) has 60 mode-2
samples before origin and 120 after, at one-minute spacing. Multiple modes
can disagree at the same timestamp. Neither completeness nor the reported
duration establishes a reviewed waveform pick. We withheld residuals.
The [original day file](../offshore-observations-v1/report.md) remains separate.

For Haida Gwaii, two 464-series deployments were inside the original model
rectangle on 28 October 2012. NOAA [used 46419 to fit the source](https://nctr.pmel.noaa.gov/queencharlotte20121027/).
46404 (45.8525° N, 128.78° W) sits only 0.8525° above the southern boundary.
A longer, wider run needs the deployment position, quality checks and
a matched model probe before any comparison.

## Reproduce

Use the [pinned solver and data](../grid-review-v1/report.md) with SOLVER
set to its executable. Preserve the [receipts](sources.json) and annual
telemetry. Start from an empty output directory and keep the baseline
in place for the other two runs.

```sh
for variant in resolution product time; do
  python -m scripts.story.tocopilla_long --variant "$variant" --solver "$SOLVER" --out /tmp/tocopilla-long
done
python -m pytest tests/story/test_point_recovery.py
```
