# What did the additional archives recover?

**40 of 41 events have at least one numerical series beyond a reference-only Honolulu query.** That is up from [25 in the narrower screen](../pacific-observations-v1/report.md). The increase reflects a wider search, not newly detected tsunamis. The remaining event, Ishigaki in 1998, has seven minute-level agency reports but no qualifying sampled series in this search.

[Event-level evidence and blockers](events.csv) · 16 December 2026 · Retrospective research only

| Evidence within the frozen cohort | Events |
| --- | ---: |
| NDBC heights and a direct or registry coastal series | 16 |
| NDBC heights without that coastal match | 19 |
| Direct or registry coastal series without NDBC heights | 3 |
| Additional dated legacy records only | 2 |
| No sampled series beyond the reference check | 1 |

A window counts if at least one numeric value survives the corresponding availability screen. This is not a completeness, quality or attribution threshold. NDBC pairs are distinct by event and station-year, not independent recordings. No agency report was counted as a series.

- [Deployment dates](offshore.md) and [station-year files](additional.md) yielded 840 numerical event–file windows across 35 events. PMEL mentions explained why a strict deployment filter misses some useful records.
- [Legacy NOAA records](legacy.md) added Aitape 1998 and Lakatoro 1999. Adak 1996 already had coastal coverage; its older bottom-pressure data are separate from the NDBC count.
- [Station history](coastal.md), [residuals](background.md) and [clock checks](clocks.md) distinguish provider responses, historical identity, flags and timing ambiguities.
- [JMA reports](jma.md) add another timing source, not proof of independent observations. Do not add the catalogs together without reconciling station and record identities.

## What still prevents a new wave layer?

A measurement at one point does not establish a propagation field. There are **no new release-ready wavefronts**. All 41 still require timed native geometry and reuse review. The [33 paired calculations](../pacific-coverage-v1/models.md) describe model sensitivity, not verified ocean travel times. Four compound events require source separation and four catalog sources intersect a non-wet model cell on at least one grid. No source was moved.

The [East Pacific Rise report](https://www.tsunami.gov/previous.events/?p=10-09-14_SEPacRise%28M7.1%29) identifies 9 October 2014, day 282. The archived image's OCR string 9/10/2014 is consistent with day/month order, but the map convention has not been verified. Shingū and Kirakira each have overlapping offshore records. Attribution remains unresolved. No reviewed physical onset with instrument history and uncertainty was established.

Of [126 archived NOS headers](coordinates.csv), eight differ from modern coordinates by more than 1 km. As a diagnostic we split three- or four-digit fractional strings into two minute digits and the remaining second digits, rejecting invalid angles. Fifteen headers admit this reading for both coordinates. Only two improved: La Push in October 2012. The literal pair 47.5447, −124.388 is 44.93 km from current metadata; 47°54′47″ N, 124°38′8″ W is 28 m away. This is a possible formatting issue, not a documented convention or relocation. The diagnostic uses parsed numbers, so original precision may be lost. No coordinates were changed.

**Next evidence needed:** the original high-rate Ishigaki trace; permission-compatible access to the [recovered 46409 pressure record](additional.md); original clock, datum and position conventions; and independent onset review. For the legacy Vanuatu case, seek the Port Vila recording date. Do not use a bulletin estimate to set it.

Replay the linked checks with the pinned raw caches, then run `python -m scripts.story.reconcile_pacific_evidence --output-dir /tmp/pacific-ledger` from the repository root. The ledger alone reads the checked-in tables. Raw files are not redistributed. Results and hashes are specific to these captures.
