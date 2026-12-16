# Seven records show less than their metadata describes

16 December 2026 · [Record checks](record-qc.csv) · [Event totals](observations.csv)

The viewer serves 63 event–station records across six of the 41 events. **Seven files contain just 25.0–66.7% of their expected time bins, although their metadata describes 91.3–96.3%.** In each case the catalog pooled two NOS files under one coverage calculation. The [catalog exporter](../../../../scripts/build_multi_event_catalog.py) attaches the pooled values to individual source slices. The released asset contains only one slice.

Rechecking the 14 normalized files against the manifest and recomputing both coverage and longest run across each pair reproduced the metadata exactly. This localizes a presentation problem, not evidence that the provider failed to record the missing part. The seven are MLLW products; no datum conversion was attempted. The other 56 records match their individual files.

| Event | Served | Passing on served bytes | Coverage mismatches |
| --- | ---: | ---: | ---: |
| Tocopilla 2007 | 3 | 3 | 0 |
| ‘Ohonua 2009 | 5 | 5 | 0 |
| Fox Islands 2011 | 6 | 5 | 1 |
| Kermadec 2011 | 6 | 5 | 1 |
| Haida Gwaii 2012 | 38 | 33 | 5 |
| Kirakira 2016 | 5 | 5 | 0 |

All six retain at least three passing display keys. Count a key within an event, not as a verified unique instrument across events. The two other events with eligible catalog keys (east of the Kurils, two; Bonin, one) remain below three.

## What a gap means here

In the 36 hours from six hours before origin up to but excluding 30 hours after, 40 of 63 exports had at least one empty or unusable bin. Across 58 one-minute and five six-minute records, 119,033 of 127,080 bins contained a finite value at a nonduplicated timestamp. Of the 8,047 unsupported bins, 7,644 had no timestamp. These are bin counts, not a duration-weighted estimate. No duplicate timestamps were found. The screen uses ≥80% support and ≥60 consecutive minutes. Passing does not establish provider QC, a common vertical reference or an arrival time.

The 41 events include 261 NTWC and 444 NCEI timed report rows. Reports are not waveforms and may refer to overlapping sites. Of 542 source references, 541 matched archived bytes: 488 normalized, 34 header-only, 18 unparsed and one stored provider no-data response. One exact capture redirect was rejected. The 18 unparsed files include nine encoded clocks, eight fractional-day candidates and one header/filename date conflict. Seek format documentation before decoding. No random-missingness assumption is justified.

**Next:** reconcile the served bytes and metadata before using these records in comparisons. Test an explicit per-file rule or verified same-instrument assembly with overlap checks. Do not bridge gaps by interpolation. No viewer or catalog files were changed.

Replay with the original public development assets and local waveform manifest, raw receipts and normalized files: `python -m scripts.story.screen_pacific_observations --source-root "$SOURCE" --output-dir /tmp/observation-replay` with a fresh destination.
