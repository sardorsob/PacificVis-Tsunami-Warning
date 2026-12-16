# Offshore records: data in 10 of 13 event windows

Among the 41 events, 13 had no local waveform source IDs, a completed pair of offline calculations and at least one strict Pacific [deployment date lead](../pacific-coverage-v1/deployments.md). We checked **all 59 distinct deployment IDs** in those 13 events, or 95 event–deployment pairs.

The [NDBC historical DART index](https://www.ndbc.noaa.gov/data/historical/dart/) listed 58 of 69 candidate station-year files. All 58 downloaded and passed gzip and receipt checks. We examined UTC samples in the same −6 to +30 hour window as the coastal screen.

| Result | Candidate pairs |
| --- | ---: |
| At least one finite, non-sentinel height | 64 |
| Timestamps but only missing heights | 12 |
| File available but no rows in window | 5 |
| Station-year file absent from index | 14 |

The 64 pairs represent 63 distinct event–station-year combinations: two Rat Islands deployment candidates refer to the same 46403 file. They span 42 deployment IDs and 10 events. Neither Aitape event nor Lakatoro had usable telemetry in this screen. This does not rule out other archives.

**Do not treat these as verified deployment records.** We matched the inventory group and calendar year, not a sensor serial number. Six pairs have different group and parent identifiers. One Nemuro window extends beyond the inventory interval. Nineteen windows contain repeated timestamps. The most frequent timestamp step was 900 seconds for 55 candidate windows and 60 seconds for 21, including rows with missing heights. These are telemetry samples, not proof of recovered 15-second recorder coverage. A numeric height is not a tsunami detection.

[Window checks](dart-windows.csv) · [Download receipts](dart-receipts.csv) · [NCEI deployment inventory](https://www.ngdc.noaa.gov/hazard/dart/). For each candidate, verify deployment identity and sampling modes, account for duplicate times and inspect gaps before considering an onset review. Keep bottom pressure and coastal water levels separate.

Replay with the [pinned Pacific inventory](../pacific-coverage-v1/deployments.csv), the NDBC directory snapshot at `data/raw/pacific-observations-v1/dart/index.html`, and original unmodified gzip files at the receipt paths. Run `python -m scripts.story.audit_pacific_dart --output /tmp/dart-windows.csv` with a fresh name. The offline script checks the captured index, URLs and hashes. Accessed 16 December 2026.
