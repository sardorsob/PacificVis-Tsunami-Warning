# Observed arrival times in Japan's tsunami bulletin

The [Japan Meteorological Agency bulletin](https://www.data.jma.go.jp/eqev/data/bulletin/tsunami_e.html) supplies **201 minute-level observed arrival reports for 16 events**. These are station reports, not waveforms. They cannot simply be added to the NTWC and NCEI totals: the same stations or measurements may appear in multiple catalogs.

[41-event crosswalk](jma-events.csv) · [Instrument rows](jma-reports.csv) · [Source hashes](jma-receipts.csv)

We screened the 1997–2022 archive by hypocenter time (within 60 seconds) and position (within 100 km on a 6,371 km sphere). These broad retrieval limits are not uncertainty estimates. Each of 21 candidates matched a different bulletin entry; the largest time and position differences were 3.43 seconds and 28.87 km respectively. Five had no instrument rows. Nineteen dates had no match; Adak 1996 is outside the bulletin period. The two Shingū earthquakes match distinct entries even though some buoy windows overlap.

The [format](https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/format_e.txt) assigns observed arrival to instrument columns 26–31, separate from the estimate and first peak. Of 401 instrument rows, 105 specify only day and hour, 68 only day and 27 have no observed time. Only complete times received UTC timestamps. We used JST minus nine hours and checked the day against the origin and next two calendar dates. Import the raw day/hour/minute field as text. Blank fields were not filled.

Ishigaki 1998 has ten instrument rows, seven with minute-level arrivals. Neither the bulletin nor the [May event summary](https://www.data.jma.go.jp/eqev/data/gaikyo/monthly/199805/monthly199805.pdf#page=21) supplies a sampled trace here. The [historical tide interface](https://www.data.jma.go.jp/kaiyou/db/tide/sea_lev_var/index_hourly.php) provides hourly data, too coarse for this check.

The [JMA notes](https://www.data.jma.go.jp/eqev/data/bulletin/data/tsunami/notes_e.txt) describe contributions from other organizations and instrument limitations. A minute field is a reporting precision, not a ±1-minute uncertainty. Establish historical station identity and review provenance before comparisons. No reported time was used to tune a model.

Replay with the three cached files: `python -m scripts.story.screen_jma_bulletin --output-dir /tmp/jma-check` (fresh destination).
