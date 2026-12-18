# What the Pacific records can tell us about timing

The [41-event evidence table](event-evidence.csv) links four kinds of evidence. **25 events had numerical records beyond a reference-only coastal check**: 15 coastal only, six offshore only and four with both. That describes the scope of this search, not confirmation of a tsunami signal. No new wavefronts or independently adjudicated first arrivals were established.

- [Seven short exports](alternates.md): four archived records matched NOAA station-datum minute values at every shared timestamp despite the archive's MLLW label. Two retained offsets and one had no minute alternative. No heights were corrected or spliced.
- [Coastal availability](coastal.md): 19 events had numerical data for a direct ID or a registry candidate. Honolulu was queried on all dates as a separate reference.
- [Offshore data](dart.md): 63 distinct event–station-year combinations across 10 events contained numerical DART telemetry. This search covered 13 of the 41 events. Zero candidates in the table means the event was outside that subset.
- [Tide residuals](residuals.md): 29 post-event blocks could be compared to a supported baseline. These were not used to choose arrival times.

## How do the reported clocks compare with the calculations?

No frozen record supplies an independent onset review with deployment identity, arrival definition, resolution, uncertainty and reviewer provenance. **Physical-onset validation is blocked.** Instead we made a narrower, descriptive comparison with published NTWC *reported* times, not bulletin estimates or residual peaks. The 444 NCEI durations were not pooled with NTWC reports.

The [comparison table](report-comparisons.csv) accounts for 261 timed NTWC rows: 152 lacked a linked reviewed position, 52 lacked a completed pair of source calculations, 40 had a dry receiver on at least one grid, three were held for printed-date ambiguity and one had a nonpositive elapsed time. That left **13 rows in five events**. Each comparison uses the reported UTC time relative to the reviewed catalog origin and checks consistency with the exported minutes. The two [frozen global calculations](../pacific-coverage-v1/models.md) use the original source and native station cells, without moving either point offshore.

| Grid | Mean modeled minus reported | Mean absolute difference |
| --- | ---: | ---: |
| GEBCO 6′ | −7.19 min | 13.54 min |
| ETOPO2v2c 2′ | −4.94 min | 13.00 min |

Each row has equal weight. Negative means earlier **on average**, not at every station. The same sites recur and only a small selected subset of coastal cells is wet on both grids. These numbers do not rank model accuracy or measure warning lead time. For example, at Baltra the two calculations were about 40 minutes earlier than the 2009 Tonga report but only 1–4 minutes earlier than the 2012 El Salvador report. A fixed station correction would obscure that difference.

## What to check next

Start with Chiniak (2018): seven additional coastal registry leads and 22 distinct offshore station-year windows with numerical data. Verify the deployment histories and actual gaps. For the two Shingū events, separate the overlapping windows before attributing a signal. Seek independent onset reviews with documented uncertainty before evaluating physical timing. Keep the [prior blocker list](../pacific-coverage-v1/blockers.csv) as the pre-acquisition baseline; its source counts refer to that earlier catalog.

Offline replay from the repository root, after the four linked screens and with frozen relief files present:

```sh
python -m scripts.story.compare_pacific_reports --output /tmp/report-comparisons.csv --budget-seconds 480
python -m scripts.story.pacific_evidence --output /tmp/event-evidence.csv
```

Use fresh output names. The second command reads the checked-in result tables. Historical research only, 16 December 2026.
