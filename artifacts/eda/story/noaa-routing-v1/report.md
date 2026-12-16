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

## Where the curves separate

The difference builds across Torres Strait. At 10.25° S we intersected the original NOAA lines with the latitude between 140° and 144° E. The table shows the easternmost and westernmost crossings, not interpolated station arrivals. Negative means earlier than the NOAA label.

| Event | Longitude | NOAA label | GEBCO difference | ETOPO difference |
|---|---:|---:|---:|---:|
| Samoa | 143.80° E | 8 h | −6 min | +8 min |
| Samoa | 140.27° E | 20 h | −291 min | −6 min |
| Santa Cruz | 143.87° E | 4 h | −4 min | −1 min |
| Santa Cruz | 140.41° E | 16 h | −297 min | −7 min |

At the eastern crossings GEBCO gives 33–34 m of water; ETOPO gives 5 m. For the same long-wave speed law, deeper cells allow faster travel. A line of crossings does not identify the wave path. The NOAA labels change progressively across the strait, which gives little reason to assume NOAA simply treated it as closed.

The [transect table](transects.csv) includes the 10° and 11° S checks. We intersected individual straight lon/lat segments, skipping seam chords, retaining separate parts and deduplicating shared vertices within features. At exact pixel boundaries the primary choice is north/east, with a second row for the southern pixel at a latitude tie. There were 71 primary crossings across the three latitudes. ETOPO reached all 71; GEBCO missed one Santa Cruz crossing on a dry pixel. Rows with no crossing are not zero differences.

## What if the model cannot go through Torres Strait?

We blocked a single land-to-land column and recalculated globally, leaving alternative paths open. On the **same shared 30-hour segments** as above, the mean delays were:

| Event | GEBCO closure delay | ETOPO closure delay |
|---|---:|---:|
| Samoa | 273.8 min | 19.9 min |
| Santa Cruz | 312.2 min | 47.5 min |

Neither model lost any regional hour-30 samples due to the closure. Across the longer lines reachable on GEBCO alone, its paired delays were 199.0 and 198.2 minutes. The early Pacific comparison did not move on either grid. Globally, 14 GEBCO cells and 41 ETOPO cells became unreachable. The barrier edited 42 wet ETOPO cells, one already unreachable. No surviving pixel became earlier.

GEBCO depends much more on this passage for these targets. Blocking the passage still left GEBCO early by 173 and 253 minutes on average, and worsened ETOPO agreement. Closure is a diagnostic, not a correction, and does not show which route NOAA used.

[Closure checks](closure/manifest.json) · [Paired changes and lost lengths](closure/paired.csv) · [Regional and control results](closure/slices.csv)

## Reproduction

Follow the [source instructions](protocol.md), including the earlier pinned archive and GEBCO inputs. The program checks the original individual 6′ results for both events at all 30 hours before accepting the comparison. Use a fresh output directory.

```sh
python -m scripts.story.compare_noaa_routing --source-root "$SOURCE" --mode baseline --output-dir baseline-replay
python -m scripts.story.compare_noaa_routing --source-root "$SOURCE" --mode closure --output-dir closure-replay
python -m scripts.story.torres_transects --source-root "$SOURCE" --output transects-replay.csv
```
