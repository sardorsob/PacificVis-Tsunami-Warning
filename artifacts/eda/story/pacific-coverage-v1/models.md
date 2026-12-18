# How often can both calculations run?

**33 of 41 events produced two global travel-time calculations.** The median event-level mean absolute difference was 8.04 minutes (range 4.41–12.39). These numbers describe sensitivity to the chosen grids, not errors against observations. They cannot validate a new atlas layer.

## Eight events without pairs

Four event pages represent unresolved sequences: Adak, Manokwari, Sola and Gizo. No point source was selected. In four more cases the catalog point landed in a non-wet cell on at least one grid:

| Source | GEBCO 6′ elevation (m) | ETOPO2v2c 2′ elevation (m) |
| --- | ---: | ---: |
| Atico | +73 | −41 |
| Tocopilla | +1,514 | +1,408 |
| Hojancha | +283 | +376 |
| Haida Gwaii | −302 | +178 |

The two wet sides were solved without a paired statistic. No source was moved offshore. For the southern East Pacific Rise, the catalog origin sufficed for calculation but did not settle a printed map date.

## What differs between grids

The [event table](models.csv) reports all 41 decisions. On each paired event 42,401 probes were reachable on both grids. The signed mean (ETOPO2v2c minus GEBCO) was negative on all 33, with median −6.89 minutes. The largest mean absolute differences were Puerto El Triunfo (El Salvador, 2012; 12.39 minutes) and Aitape (2002; 10.73 minutes). Global averages do not constrain discrepancies at an island, in shallow channels or along a coast.

Use the [existing spherical fast-marching calculation](../noaa-routing-v1/protocol.md) on native negative-elevation cells, with the same catalog coordinates and clock. Depth product, resolution, connectivity and source-cell centers change together. At 64,800 fixed 1° strata, sample the shared pixel center 0.55° north and east of each southwest corner. Weight each by its spherical stratum area, including polar rows. These sampled areas are not surveyed ocean area. Average signed and absolute minutes only over common finite samples, including values beyond 30 hours.

The “only within 30h” counts include probes that the other grid never reaches. The “neither within 30h common” count excludes unreachable probes. **Do not add these columns to reconstruct common support** or use them as matched timing disagreement rates.

Replay: with the two pinned relief files and frozen coverage CSV present, use `python -m scripts.story.screen_pacific_models --output /tmp/models-replay.csv --budget-seconds 550`. Use a new path. The budget limits starting a solve, not its completion. Check status for every event; an interrupted snapshot is not a final result. No wave height, observed onset, warning time or forecast is estimated.
