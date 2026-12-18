# Where an offshore record might exist

The [NOAA DART inventory](https://www.ngdc.noaa.gov/hazard/dart/) gives a new place to look for **16 of the 18 events without prior waveform source IDs** in this catalog. The other two, Adak (1996) and Ishigaki (May 1998), predate the first listed Pacific deployment start, 3 July 1998. That says nothing about other instruments or archives.

On 16 December 2026 we screened 368 distinct Pacific deployment IDs from the [inventory JSON](https://www.ngdc.noaa.gov/hazard/json/dart_inventory.json) against all 41 origin dates. For 39 events at least one interval strictly enclosed the UTC calendar date: 891 event–deployment pairs (758 tagged `report_15sec`, 133 tagged `report_15min`). Four additional pairs hit an endpoint and remain separate because deployment times and time zones are not specified. These inventory tags do not guarantee sampling frequency on the day.

[Candidates by event](deployments.csv) retain deployment IDs, groups, intervals and class labels. Counts are neither independent gauges nor verified records. No distance, operating status at event time, usable samples or tsunami signal was inferred. Next check station positions for that deployment, actual file windows, gaps and QC before considering any offshore comparison. Bottom pressure is not a coastal gauge record or a wavefront.

To replay, retain the original JSON at `data/raw/pacific-coverage-v1/dart_inventory.json` (SHA-256 pinned in the [screen](../../../../scripts/story/screen_pacific_deployments.py)). Use `python -m scripts.story.screen_pacific_deployments --output /tmp/deployments-replay.csv` with a fresh output path.
