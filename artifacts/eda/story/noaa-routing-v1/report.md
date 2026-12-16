# Why do the northern Australia contours differ?

## Source location or relief?

The catalog coordinates do not explain the hours of disagreement. Changing from USGS to NCEI coordinates left Samoa unchanged. Santa Cruz moved one 2′ cell north, delaying the calculated time by **8.7 seconds** on average on the reachable part of its northern Australia hour-30 line. At 6′ the containing cell did not change for either event. Catalog clocks differed by less than a tenth of a second.

Changing the grid with the USGS source fixed had a much larger effect. The following comparison uses **only locations reachable on both grids**. Each entry is a length-weighted mean absolute difference from the published NOAA time labels, in minutes. These labels come from another calculation, not observed waves.

| Event and region | Shared length / available | GEBCO 6′ | ETOPO2v2c 2′ |
|---|---:|---:|---:|
| Samoa, all contours 1–30 h | 417,925 / 431,562 km | 16.8 | 4.9 |
| Santa Cruz, all contours 1–30 h | 417,599 / 432,671 km | 18.4 | 5.1 |
| Samoa, early Pacific control | 19,108 / 19,239 km | 3.0 | 1.0 |
| Santa Cruz, early Pacific control | 20,596 / 20,622 km | 3.7 | 1.2 |
| Samoa, northern Australia at 30 h | 270.6 / 668.5 km (40.5%) | 446.5 | 3.0 |
| Santa Cruz, northern Australia at 30 h | 43.9 / 446.7 km (9.8%) | 565.2 | 10.3 |

**The small regional ETOPO differences are conditional.** Only 61 of 155 Samoa midpoints and 10 of 106 Santa Cruz midpoints survived. The two-event mean absolute difference over all hours fell from 17.6 to 5.0 minutes, weighting events equally. That broader result covers about 97% of the line length, but it cannot fill in the missing regional comparisons. Differences from [previous estimates](../bathymetry-refinement-v1/report.md) reflect different sets of matched locations.

[Protocol and data sources](protocol.md) · [Results by hour](baseline/event-hour.csv) · [Coverage](baseline/slices.csv) · [Paired shifts](baseline/paired.csv) · [Source cells](baseline/sources.csv) · [Input and output hashes](baseline/manifest.json)

## Reproduction

Follow the [source instructions](protocol.md), including the earlier pinned archive and GEBCO inputs. The program checks the original individual 6′ results for both events at all 30 hours before accepting the comparison. Use a fresh output directory.

```sh
python -m scripts.story.compare_noaa_routing --source-root "$SOURCE" --mode baseline --output-dir baseline-replay
```
