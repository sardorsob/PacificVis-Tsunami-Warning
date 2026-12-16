# Offshore measurements in the deployment search

[Window audit](offshore.csv) · [283 new downloads](dart-receipts.csv) · [58 earlier downloads](../pacific-observations-v1/dart-receipts.csv) · [NDBC index](https://www.ndbc.noaa.gov/data/historical/dart/).

For 39 of 41 event dates, at least one Pacific deployment interval strictly contained the origin date. Adak 1996 and Ishigaki 1998 had none. Of 368 distinct requested station-years, the pinned archive index listed 341, all retrieved and parsed. One 2009 file for 46407 also contained 5,760 rows stamped 2007. We excluded those from its 2009 windows.

The 891 deployment candidates give 885 distinct event–file windows from six hours before origin to 30 hours after. Count only the canonical row of each window. **703 windows across 35 events** contain unambiguous finite heights. Another 94 windows are empty, 42 have only missing heights and 46 lack a listed file. None of those last three categories establishes that no wave occurred.

The gap checks exclude 804 conflicting timestamp instances across 111 windows. We retain identical repeats only once per timestamp for pooled spacing. In 149 of the 703 windows, an edge distance or interior spacing exceeds 15 minutes. This is descriptive: sampling modes vary. The Shingū pair share four overlapping station files and the Kirakira pair share 33. They are not independent observations of distinct tsunamis.

A WMO code, inventory position and date overlap cannot verify which instrument produced a sample. Neither a reporting mode change nor dense coverage establishes an arrival. Replay with the pinned inventory, index and both raw caches: `python -m scripts.story.resolve_dart_windows --output /tmp/offshore.csv` (new file).
