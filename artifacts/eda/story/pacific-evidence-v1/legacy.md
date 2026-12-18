# Records predating the current buoy inventory

The [NOAA PMEL database](https://ftp.pmel.noaa.gov/tsunami/database/) yielded dated measurements for two events without earlier non-reference coverage, plus older bottom-pressure data for a third. [24 files checked](legacy.csv) · [Requests and hashes](pmel-receipts.csv). These are selected records, not an exhaustive census.

| Event | What was recovered | Remaining constraint |
| --- | --- | --- |
| [Andreanov / Adak, 1996](https://ftp.pmel.noaa.gov/tsunami/database/t19960610andreanov/pmel_bpr/) | Seven bottom-pressure files, each with 8,640 numeric 15-second slots in 36 hours | Compound event. WC67 reports interpolation; WC68 and WC69 report estimated positions. |
| [Aitape, 1998](https://ftp.pmel.noaa.gov/tsunami/database/t19980717papau_new_guinea/) | Eleven one-minute NOS files plus three PTWC files. Malakal has 1,050 of 1,080 slots and Yap 1,020 of 1,080. | Distant stations, not local arrivals. Papeete reports 101 points removed. Numeric slots need not be original observations. |
| [Lakatoro, 1999](https://ftp.pmel.noaa.gov/tsunami/database/t19991206vanuatu/rawdata/AAREADME.txt) | The archive notes identify November 26 despite the December 6 folder name. Lautoka has 2,160 dated minute slots and Funafuti 1,981. | Port Vila has 5,040 time-of-day rows but no calendar anchors. The supplied ETAs are calculations, not observations. |

For the [packed data](https://nctr.pmel.noaa.gov/database_ftp.html), we checked calendar UTC against fractional day, cadence, count and the header's missing-value code. Across the full PTWC files, 101 flagged values were excluded. For Vanuatu we require a dated on-hour row, use subsequent valid rows within that hour only, and reset at malformed lines. Funafuti has 13 malformed lines and 374 unanchored rows across the file. We did not interpolate, date Port Vila by analogy or infer signal onset.

The [2003 Alaska directory](https://ftp.pmel.noaa.gov/tsunami/database/t20030925hokkaido/wcatwc/Ak/) contains Adak and Dutch Harbor day 269 files matching both retained headerless records line for line after line-ending normalization. They are copies. The [format note](https://ftp.pmel.noaa.gov/tsunami/database/t20030925hokkaido/wcatwc/a_readme.txt) describes modified Julian seconds and 15-second data; the linked example reads floating-point day values first. That does not specify the retained integer column's epoch and scale. Do not use it to endorse a one-day shift. A separate Peru Adak file exceeded the 500,000-byte retrieval limit (receipt 000, local size stop, not a provider no-data response).

Replay: `python -m scripts.story.inspect_pmel_history --output /tmp/legacy.csv` with the saved PMEL responses. The 36-hour window is [−6, +30) hours relative to the frozen origin. Retain the raw bytes locally. No source was added to the atlas.
