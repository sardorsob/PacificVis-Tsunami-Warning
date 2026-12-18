# What the archive links contain

16 December 2026 · 41 development events without published atlas contours.

All 41 archived NTWC event pages still matched their frozen hashes. The [PMEL index](https://nctr.pmel.noaa.gov/database_devel.html) lists 17 same-day candidates and one adjacent-day candidate (Haida Gwaii, 27 vs 28 October 2012 UTC). The [NCEI significant-events page](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/recent-significant-events) had no heading within a day of these origins. This is a limited index, not an exhaustive search. The [live NCEI contour inventory](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer?f=pjson) again returned HTTP 503. That is an access failure, not evidence of absence.

Of 18 prior PMEL leads, one was the index itself. Of 17 linked event pages, 14 had no qualifying timing or file link under the [screen](../../../../scripts/story/screen_pacific_archives.py). The other three deserve separate treatment:

- The [New Zealand](https://nctr.pmel.noaa.gov/newzealand20160901/) and [Solomon Islands](https://nctr.pmel.noaa.gov/solomon20161208/) pages label rendered images as maximum amplitude with travel-time contours. A JPEG or PNG does not supply timed vector lines.
- The [El Salvador KMZ](https://nctr.pmel.noaa.gov/elsalvador20120826/ElSalvador.kmz) returned 71,784 bytes (SHA-256 `81f5459ee180ce98d8c275846cf3c1f34e98b495f19ed54d7834f466d90244e8`). Inspection of `doc.kml` inside the ZIP found six ground overlays for maxima and color bars, two line strings for grid outlines and no TimeStamp or TimeSpan. This is not a propagation sequence.

The 1999 Vanuatu index date (26 November) conflicts with the FTP path (6 December). El Salvador's URL says 26 August, the index says 27 August. Treat each as an identity check, not a date correction. No FTP content retrieved. No new native contour product verified.

[Per-event evidence](archives.csv) · [19 HTML receipts](receipts.csv). For offline replay, put original HTML matching each digest in `data/raw/pacific-coverage-v1/<key>.html` (legacy key `dart` denotes the significant-events page, not the deployment database). Use the checkout holding frozen NTWC pages as SOURCE. Run `python -m scripts.story.screen_pacific_archives --source-root "$SOURCE" --output /tmp/archives-replay.csv` with a fresh output name. The KMZ inspection and live service check are separate from the offline script. No reuse decision or event match follows from a hit.
