# Which reported times can be shown by hour?

For 16 of the 41 earthquakes without published contours in the local atlas, the Japan Meteorological Agency (JMA) bulletin contains at least one instrument report with a complete observed time. All **201 complete times** agree with the bulletin’s own travel field to within one minute. This checks transcription and clock consistency, not wave onset or uncertainty.

[Hourly counts and exclusions](events.csv) · [Instrument-level checks](clocks.csv) · [Source records and receipts](../pacific-evidence-v1/jma.md) · 16 December 2026

## What the bulletin supports

We read the [1997–2022 bulletin](https://www.data.jma.go.jp/eqev/data/bulletin/tsunami_e.html) again from the archived bytes. The screen admitted a unique candidate origin within 60 seconds and 100 km of a catalog event. It found 21 candidates, five without instrument rows. Another 19 events had no match and one was outside the bulletin years. These are different reasons for not drawing a chart.

We checked station and instrument codes within each event and used the [observed time and travel fields](https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/format_e.txt), not the estimate or first peak. We resolved dates on the origin day or next two days in Japan Standard Time before converting to UTC. Of 401 rows, 105 specified at most the hour, 68 only the day and 27 no observed time. We did not impute minutes or plot those 200 rows.

For each complete time we subtracted the JMA origin, then subtracted the reported travel duration. Differences ranged from −50.65 to −6.80 seconds. We allowed an absolute discrepancy of up to 60 seconds because the travel and observation fields lack seconds. This is an internal consistency rule, **not** a measure of timing accuracy. The two fields are not independent observations.

The 30 one-hour bins include the lower bound and exclude the upper bound. No complete report fell outside the interval. We used elapsed time before rounding: lines 189 and 1715 fall just short of 22 and 2 hours respectively, despite the travel fields reading 2200 and 0200. Counts describe instruments, not unique stations. Station continuity, signal attribution and independent onset review remain unresolved. Other catalogs may contain the same measurements; do not add the counts across sources.

## Reproduce

With the pinned JMA archive under `data/raw/pacific-evidence-v1/jma/`, run `python -m scripts.story.validate_pacific_clocks` from the project root. The script checks hashes, matches native rows to the earlier extraction and writes both tables. Import source fields as text to preserve leading zeros.
