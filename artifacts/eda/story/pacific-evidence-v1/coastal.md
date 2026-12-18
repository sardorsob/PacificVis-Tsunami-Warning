# Which historical stations can we identify?

All 119 registry candidates could be traced to NCEI records. That links reports and names, not instruments. The [177 checks](coastal-history.csv) cover 52 NOAA IDs on 41 event dates. The [metadata receipts](metadata-receipts.csv) capture [NOAA station details and datums](https://api.tidesandcurrents.noaa.gov/mdapi/prod/) on 16 December 2026.

The 13 queries without numeric data are exactly the 13 with a reported removal before the event. Ten received a no-data message. The other three returned HTTP 400 for 9963950; the metadata does not explain the HTTP error. The other 164 queries returned numbers. Honolulu is a fixed reference where indicated, not automatically an event station.

Today's datum acceptance postdates 94 event–station pairs, predates 80 and is unavailable for three. Do not transfer modern offsets to historical measurements. The seven short-export datum comparisons are sensitivity checks, not adjustments.

For Chiniak, Alaska (2018), the seven registry leads run from Neah Bay to South Beach in Washington and Oregon. They do not locate the separate Kodiak or Old Harbor reports. Confirm the deployment, sensor continuity and event-era reference before treating a pair as the same physical gauge. A label and a nearby position are insufficient.

Replay from the repository root with the pinned local acquisition data: `python -m scripts.story.check_coastal_history --source-root "$SOURCE" --output /tmp/coastal-history.csv` (new destination).
