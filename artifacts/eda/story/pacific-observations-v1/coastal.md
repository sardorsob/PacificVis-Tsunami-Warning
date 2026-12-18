# Coastal observation availability across 41 events

**19 events returned measurements for a direct station ID or a geographic lead.** Adding the fixed Honolulu reference brings the count to 41. This is a test of historical data availability, not 41 detections.

[Six-minute windows](water-levels.csv) · [Search roster](roster.csv) · [Additional receipts](expansion-receipts.csv)

| First applicable search rule | Windows | Numeric | All 360 bins verified, no flags |
| --- | ---: | ---: | ---: |
| Documented NOS or CO-OPS ID | 67 | 67 | 41 |
| Additional registry lead | 77 | 64 | 23 |
| Honolulu reference alone | 33 | 33 | 22 |
| Total | 177 | 164 | 86 |

Direct keys span eight events. For other candidates, compare NCEI positions to the 31 October 2026 [historical water-level registry](https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=historicwl). Require a unique tidal station within 1 km with identical uppercased text before the first comma. This is a search heuristic only. The registry does not establish an instrument or deployment at the time. Honolulu (1612340) was checked at every date, counted only once per event. Never infer local coverage from this reference.

Use [CO-OPS six-minute observations](https://api.tidesandcurrents.noaa.gov/api/prod/), UTC, metres, MLLW, −6 to +30 hours. Exclude duplicate timestamps and nonfinite samples. Of 164 windows with numeric data, 162 had at least one bin marked verified with all four [quality flags](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html) clear. The others were Honolulu for the January 2009 Kuril event and Midway for Haida Gwaii. Numeric is not synonymous with verified and clear.

Ten requests produced provider no-data messages. All three HTTP 400s were Valparaíso (9963950). A diagnostic request confirmed no MLLW for that station. The [three station-datum retries](retry-STND.csv) all returned no-data messages ([receipts](retry-receipts.csv)). These observations do not settle availability at another provider.

Replay with the pinned registry, source manifest and app assets. Use `python -m scripts.story.expand_pacific_windows --source-root "$SOURCE"` with one option at a time: `--output <fresh roster path>`, `--audit <fresh water-levels path>`, `--audit-retry <fresh retry path>`. The two audits use the local cached bytes, including the [seven earlier cases](alternates.md). Only for new captures use `--fetch` with the frozen roster, then `--fetch-retry` with the original audited table. Existing captures are never replaced.
