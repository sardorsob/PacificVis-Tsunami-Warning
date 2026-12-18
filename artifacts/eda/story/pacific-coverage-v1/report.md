# What can be recovered for the 41 Pacific events?

**None of the 41 has a newly verified published wavefront.** That does not mean the observations are missing. All 41 have timed station reports, six have downloadable station records, and 33 support a pair of offline travel-time calculations. Each answers a different question. The eight existing published layers among 49 development events remain unchanged.

[Shared event and blocker list](blockers.csv) · [Frozen event list](../contour-coverage/2026-12-16__1704__contour-coverage__84125d5/coverage.csv) · 16 December 2026

| Question | Result | Limit |
| --- | --- | --- |
| Can we recover published geometry? | [24 NTWC image candidates, 18 PMEL date leads](archives.md) | No new timed vectors verified. NCEI inventory refresh failed with HTTP 503. |
| Could there be offshore observations? | [39 dates inside a DART deployment interval](deployments.md) | Calendar overlap only. Neither instrument operation nor a signal was checked. |
| Do the station exports match their descriptions? | [56 of 63 match; seven use pooled coverage](observations.md) | A missing bin alone does not fail a record. No arrival picks were made. |
| Can we calculate a field on both grids? | [33 paired, four dry-source exclusions, four sequence holds](models.md) | Model disagreement is not accuracy. A 30-hour exclusive may reflect an unreachable probe on the other grid. |

## Where to look next

1. **Repair the seven coverage mismatches first.** All seven can be investigated from files already held. Recompute what readers actually receive, or verify and assemble the complete records before reporting pooled coverage. Recheck the station threshold after any change.
2. **Check offshore files for a small contrasting set.** Of 18 events with no prior source IDs, 16 have DART date leads; 13 of those also have both model runs. Chiniak (2018) has 31 interval leads and Aitape (1998) has one. Check historical positions, file availability and time support before expanding. The two Shingū events on 5 September 2004 share the same four date leads. A date alone cannot assign a signal to either source.
3. **Group the stalled cases.** Seek clock conventions for the 17 older headerless files; review the separate header-date conflict. Resolve historical instrument identities and the Wake reference discrepancy before combining products. Seek documented source geometry for the dry cases. For sequences and contradictory dates, check origin clocks and component identities before attributing a map. Retry the native inventory separately from the archive links. Do not treat a temporary outage as a permanent negative.

The list keeps multiple reasons per event and one suggested next check. `no_viewer_records` means no released trace, not no reports. `native_geometry` and `reuse_review` remain open for every new layer. A DART lead or successful calculation clears neither. The printed East Pacific Rise date remains unresolved. Earlier [northern Australia routing results](../noaa-routing-v1/report.md) remain a separate control problem.

To rebuild the list, replay the linked screens with their frozen inputs, then run `python -m scripts.story.screen_pacific_blockers --output /tmp/blockers-replay.csv` with a fresh destination. It reads the four result tables here, rejects mismatched identities and unfinished runs, and joins by event ID, not place or date. No forecast, warning or operational guidance is provided.
