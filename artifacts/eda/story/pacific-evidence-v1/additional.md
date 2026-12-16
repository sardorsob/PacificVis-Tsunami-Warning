# What the deployment dates missed

The [additional search](additional.csv) found **137 more event–file windows with unambiguous heights**, across 29 events already represented in the [strict search](offshore.md). Of the other additional windows, 57 were empty and 53 contained only missing heights. This does not increase event coverage or assign the extra observations to a deployment.

We checked every listed station-year with a two-digit prefix represented in the Pacific inventory candidates (21, 32, 43, 46, 51, 52, 54, 55) for the 41 event years. This is a retrieval heuristic, not a basin or location test. Excluding event–file pairs already screened left 247 windows in 119 files: [109 new captures](additional-receipts.csv) and ten previously captured years. The same timestamp, height and conflict rules apply.

## Could the broader search recover published examples?

We checked five-digit station mentions in the text of 17 frozen, same-day PMEL event pages. [25 mentions across 11 events](mentions.csv) each had numerical support. Five were outside the event-specific deployment filter: 55012 in 2009 and 55012 and 55023 in both 2010 and 2016. A page can mention a comparison station without identifying an onset there. A date match alone cannot separate nearby events.

For [Chiniak in 2018](https://nctr.pmel.noaa.gov/alaska20180123/), all nine named buoys had data. NOAA describes a **first peak** at 46409 about ten minutes after origin, not an independently reviewed first arrival. The [NTWC event table](https://www.tsunami.gov/previous.events/?p=1-23-2018_Kodiak) distinguishes estimates, observed arrivals and maxima; Kodiak and Old Harbor are different coastal instruments.

The [46409 archive](https://www.ngdc.noaa.gov/hazard/dart/deployments/46409/?deployment=46409_20160703to20180606) lists the 2016-07-03 to 2018-06-06 deployment at 55.30000° N, 148.51530° W. Its embedded record identifies `46409_20160704to20180605_qc.csv.gz` (40 MB). The [host rules](https://www.ngdc.noaa.gov/robots.txt) exclude automated retrieval under `/thredds/`. We did not fetch it. An authorized manual copy with metadata would enable a direct comparison to the NDBC stream, not automatically an onset label. Archive page SHA-256: `f25e27bbf18b2d650aeed4d513ea02d942ea1534f1b5c953a395e781fc751795`.

Replay with the earlier pinned archives and caches from the project root: `python -m scripts.story.extend_dart_inventory --output-dir /tmp/dart-extra` (fresh destination).
