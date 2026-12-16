# Can another NOAA product repair the seven short exports?

**The data exist for most windows, but the heights cannot be spliced safely.** The [original seven mismatches](../pacific-coverage-v1/observations.md) were caused by attaching a two-file coverage statistic to one served file. Here we examined alternative observations from [NOAA CO-OPS](https://api.tidesandcurrents.noaa.gov/api/prod/), not replacement metadata.

For each event use the 36 hours from six hours before the earthquake to 30 hours after, end excluded. Count finite values at unique timestamps in cadence bins. All seven six-minute products had 360 numeric bins; this does not mean every value was unflagged. The one-minute product is preliminary. The following offsets use **only exact shared UTC timestamps** between that product and the two archived slices. No rounding, interpolation or level adjustment was applied.

| Station | Numeric minute bins / 2,160 | Shared times with archive | MLLW minus archive (m) | STND minus archive (m) |
|---|---:|---:|---:|---:|
| 9464212 St. Paul | 2,160 | 934 | −8.413 | −7.974 |
| 1820000 Kwajalein | 2,157 | 1,109 | −0.890 | 0.000 |
| 1612480 Mokuoloe | 2,160 | 793 | −0.890 | 0.000 |
| 1617433 Kawaihae | 2,160 | 793 | −0.802 | 0.000 |
| 1619910 Midway | 2,146 | 781 | −0.824 | 0.000 |
| 9442396 La Push | 2,160 | 792 | −2.243 | −0.666 |
| 9462620 Unalaska / Dutch Harbor | No minute data | 0 | — | — |

Offsets are medians. Some archived timestamps lie off the minute. The files label their heights as mean lower low water (MLLW), yet four medians match station datum (STND) more closely. This does not identify the original sensor or prove a mislabeled datum. At St. Paul and La Push neither request reconciles the levels. For Unalaska, the six-minute product is a different sampling process. Keep all seven separate pending instrument, historical reference and processing checks.

[MLLW results](alternates.csv) · [STND sensitivity](datum-check.csv) · [MLLW receipts](seven-receipts.csv) · [STND receipts](datum-receipts.csv). On 16 December 2026 all 28 requests returned HTTP 200, including two provider no-data messages. Heights are metres; QC flags are retained.

For replay from the repository root, use the original local source checkout as SOURCE and new output paths. The offline audit uses the cached responses named in the receipts; the fetch command is only for a new capture in an empty destination.

```sh
python -m scripts.story.fetch_pacific_windows --fetch
python -m scripts.story.fetch_pacific_windows --fetch --station-datum
python -m scripts.story.audit_pacific_alternates --source-root "$SOURCE" --output /tmp/alternates.csv
python -m scripts.story.audit_pacific_alternates --source-root "$SOURCE" --station-datum --output /tmp/datum-check.csv
```
