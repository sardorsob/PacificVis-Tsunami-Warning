# Can the archived station clocks be recovered?

[18 file checks](clocks.csv) · [17 candidate NOAA comparisons](clock-receipts.csv). These diagnostics do not change the archived files, establish historical identity, or supply onset observations.

The [2001 Peru](https://www.tsunami.gov/previous.events/?p=06-23-01) and [2003 Tokachi-Oki](https://www.tsunami.gov/previous.events/?p=09-25-03) event tables label the downloads as starting at 00:00 UTC on June 24 and September 26 respectively. We tested these against the retained bytes and separately requested NOAA MLLW water levels for plausible station names. The products may share an instrument. These are not independent timing validations.

- Nine integer clocks read as centiseconds from 1858-11-17 begin about one day **before** the page labels. Shifting that interpretation forward one day gives correlations of 0.99837–0.99995 with the candidate data. This supports checking a one-day epoch difference, not silently changing timestamps.
- Eight fractional clocks read as one-based day of year start about 48–60 minutes before the listed start. All eight have absolute correlations above 0.999 without shifting. Port Orford and San Francisco are inversely correlated with their candidates. Port San Luis also has a backward clock step. Do not infer a universal sign, time offset or vertical reference.
- Honiara file 104 has **1,428** distinct samples on 14 April 2014. Its epoch and printed UTC columns agree throughout, and the prior file ends at 23:59 on the 13th. The filename agrees with the rows but the header says the 13th. Twelve minute slots are absent. Retain the conflict until a source-specific precedence rule is approved.

For the headerless files we paired the nearest native value in each six-minute bin with a verified, clear NOAA observation, excluding conflicting equidistant values and nine suspected ±99999.99 fill rows. For each whole-day shift (−1, 0, +1), we report the pair count and Pearson correlation with at least 60 pairs. Support differs by shift. At Seward, retaining suspected fill values gave +1-day correlation 0.02611; excluding them gave 0.99878. Repeating tides, shared instruments and the exploratory choice of shifts limit interpretation. Confirm clock conventions, sign, units and station history with the provider before reuse.

Replay: `python -m scripts.story.inspect_archived_clocks --source-root "$SOURCE" --output /tmp/clock-checks.csv` using the original frozen waveform manifest, its raw files and the saved comparison responses.
