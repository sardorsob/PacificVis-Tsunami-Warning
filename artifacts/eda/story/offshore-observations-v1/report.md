# No retained instrument matches an offshore model probe

The four local experiments have three output locations each. **None of the
240 archived files establishes a measurement at a modeled location.** The
nearest usable coordinates in the Chile and Canada rectangles are 148 km
and 188 km from the closest probe. A time shift cannot resolve that spatial
mismatch. No onset error, amplitude error or historical forecast score was
calculated.

| Catalog case | Raw files | Inside the rectangle with numeric samples in the first 24 min | Closest such file | Timed reports in the first 24 min |
| --- | ---: | ---: | --- | ---: |
| Atico | 7 | 0 | Unresolved headers | 0 |
| Tocopilla | 10 | 2 | Iquique, 147.882 km | 1 |
| Hojancha | 2 | 0 | Both sites outside | 0 |
| Haida Gwaii | 221 | 36 | Langara Point, 187.918 km | 1 |

## Eligibility and evidence

We required a verified deployment and position, a solver series at that
location, compatible origins and elapsed times, usable observations with
documented quality and datum, and evidence the source was not fitted to
that record. The [runs](events.csv) use research scenario clocks. Their
saved traces sample elapsed 0–1,440 seconds every minute. Reported times
are separate evidence. The two within 24 minutes are Antofagasta (4 min)
and Henslung Cove (15 min). Neither is an independently reviewed waveform
pick at a probe.

The [file screen](windows.csv) checks paper-manifest hashes for 168
Internet Archive station files and 72 NOAA CO-OPS products. It compares
positions to the actual probe coordinates with longitude wrapping. Heights
are never pooled. The counts refer to files, including day slices, products
and alternative retrievals of the same sensor. The 36 Haida windows inside
the domain with numeric samples have 16 distinct header codes. Codes are
leads to deployment identity. The 41 local viewer files are derivatives.
Five Haida assets differ from the earlier individual-file QC receipt.
Current bytes reconcile to the pinned catalog. The earlier file statistics
cannot be assigned to the changed assets.

* **Atico.** The seven 2001 day files have no self-describing headers. We
  withheld their clock and location rather than assigning station codes by
  filename. The wider screen has five numeric CO-OPS receipts. These are
  receipt evidence only. Kahului contributed to the historical inversion,
  and Honolulu was compared in that study. The independent USGS pilot is a
  different reconstruction. [NOAA study, p. 22](https://nctr.pmel.noaa.gov/Pdf/tang2984_low_res.pdf#page=22)
* **Tocopilla.** IA DART 32401 (−19.708°, −74.82°) differs by 17.917 km
  from its linked report position. It was 327.204 km from the nearest
  probe, with only one uniquely timed numeric reading during the 24-minute
  screen. Its header declares unfiltered water depth in mm. DART 32412
  lies outside the domain. Both have duplicate timestamps and an internal
  gap of 3,602 s in the study interval. The NOAA reconstruction used DART
  inversion and its event page does not resolve membership by instrument.
  [NOAA event](https://nctr.pmel.noaa.gov/chile20071114.html)
* **Hojancha and Haida Gwaii.** Exclude DART 43413 and 46419 respectively
  from independent validation of the published fits. The archived
  deployment inventory contains date leads for both. The prior DART
  telemetry screen targeted other events, so it provides no direct
  station-year evidence here. Other Haida pressure records include
  Langara, Winter Harbour, Sitka and Neptune05. They are off-probe.
  [NOAA Costa Rica](https://nctr.pmel.noaa.gov/costarica20120905/) ·
  [NOAA Canada](https://nctr.pmel.noaa.gov/queencharlotte20121027/)

## Recheck locally

Run `.venv/bin/python -B -m scripts.story.offshore_observations --out /private/tmp/offshore-replay`
from the frozen checkout with a fresh destination, approved local bundles
and retained station files. Check results against [audit.json](audit.json).
The audit cross-checks archive epoch and UTC columns and verifies CO-OPS
ID, GMT and units. It counts finite values at unique timestamps in the
hour preceding the catalog origin and from zero through 24 minutes. The
maximum internal gap excludes uncovered edges. Duplicate seconds are
withheld even when values match. Nominal slots describe cadence only,
particularly for the variable DART streams. QC fields are retained as
provided. Numeric availability does not establish instrument health,
a tide-corrected residual or tsunami attribution. No baseline was fitted,
no gauges were moved and no observations were used to tune the modeled
thresholds. Missing archives here do not imply data are unavailable elsewhere.

## Further public records

The [2′ station check](../atico-hawaii-v1/audit.json) evaluates the 38
in-domain records above without moving coordinates. Thirteen files have
wet pixels on both grids. Only 32401 and Neptune05 (8812a) have all nine
pixels wet in both 3 × 3 neighborhoods. The latter is 622 km from the
nearest model probe. Wet cells alone cannot establish a sensor location.

We separately downloaded [16 annual NDBC files](../regional-dart-v1/receipt.json)
from the [public DART archive](https://www.ndbc.noaa.gov/data/historical/dart/).
The search covers code prefixes 324 for Tocopilla, 434 for Hojancha and
464 for Haida Gwaii in each event year. Prefixes select candidates only.
The [telemetry counts](../regional-dart-v1/windows.json) keep mode 2 separate
because different modes can share timestamps and disagree. Thirteen files
have 120 distinct finite, non-sentinel minute samples in the first two
hours. Eleven also have all 60 in the preceding hour. Windows include
their start and exclude their end.

DART 32401 has a complete 180-minute mode 2 sequence spanning the reported
40-minute arrival. The annual file improves on the earlier day slice.
It does not resolve the 17.9 km coordinate discrepancy, identify the
inversion gauges or extend the 24-minute model window. Keep the two
records separate. The next test requires a verified historical position,
independence from the fit and a longer simulation at that position.

For a local recheck, retain index.html and the listed gzip files under
data/raw/regional-dart-v1. Run `python -m pytest tests/story/test_sasz.py`
with those files present. The test replays the telemetry screen and compares
it with the saved counts. The [Atico study](../sasz-v1/report.md) covers
the additional Honolulu and Hilo records separately.
