# Where the atlas can recover coverage

16 December 2026 · Historical research only. The map shows calculated travel times, not measured wave height, warning time or a live forecast.

Of 49 development events, eight have published contour layers. All 41 others have reported timing information, six also have station traces, and **none gained a release-ready wave layer**. A gauge series measures a location. A moving front needs timed geometry across the ocean.

## What the archives yielded

- The [NCEI service](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer) listed 21 layers in the October 31 snapshot. None fell within one calendar day either side of these 41 UTC origins. This was a screen, not an identity match. Live JSON returned HTTP 503 even on retry; the indexed service page is not a verified refresh. [NCEI reports migration disruptions](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis). Retry the index before declaring any permanent gap.
- We checked 41 distinct NTWC page hashes and recovered 24 distinct full JPEGs (5,223,508 bytes). All six events with station records have map candidates, as do 18 others. No reviewed link on the other 17 pages: 16 events from 1996–2006 and February 2009 Sarangani/Talaud (amplitude is not time). This screen uses reviewed links, not a general crawler or evidence of nonexistence.
- Hold Manokwari, Sola and Gizo for sequence attribution; Adak is also compound but has no reviewed map. Keep both Shingū events and April 12/13 Kirakira distinct. For 15 images we captured apparent printed origins by OCR, not authoritative transcriptions. The [East Pacific Rise image](https://www.tsunami.gov/previous.events/10-09-14_SEPacRise(M7.1)/Images/TTTnd5nka-01.jpg) visibly says 9/10/2014 against October 9 UTC. Resolve date order before reuse. No event ID, datum, projection or license is inferred from pixels.
- Start with [Haida Gwaii](https://www.tsunami.gov/previous.events/?p=10-28-12): 38 app stations. Its static map shows 03:04:10 UTC versus 03:04:08.820 in the app. The [PMEL page](https://nctr.pmel.noaa.gov/queencharlotte20121027/) separately describes modeled arrival contours over amplitude. Seek original gridded times or linework, coordinate reference, model/source version and reuse terms. Do not assume different products share an origin or digitize through labels.
- [PMEL directory](https://nctr.pmel.noaa.gov/database_devel.html): 18 date/geography leads, not verified matches, including five among the 17 without reviewed JPEG links (1996 Andreanov, 1998 PNG, 1999 Vanuatu listing, 2001 Peru and 2003 Hokkaido). [Station files](https://nctr.pmel.noaa.gov/database_ftp.html), model pictures and [unit-source scenarios](https://nctr.pmel.noaa.gov/propagation-database.html) are not event-specific time grids. [TsuCAT](https://nctr.pmel.noaa.gov/TsuCAT/) includes historical simulations; event coverage, export and reuse still require checking.

## Station recovery, separately

Of the 35 without app traces, 17 have prior source IDs; 18 have none in this catalog. Across all 41 gaps, 541 of 542 source references matched local bytes. The 542 dispositions are 488 normalized sample sources, 34 header evidence, 18 unparsed, one stored no-data response (Tonga 2009, 1770000 one-minute), and one rejected archive redirect (Vanuatu 2010, sprg_A_2010.360). A local file is not necessarily usable. Recheck exact capture identity, never follow a replacement blindly.

- Seven events have 22 other series codes meeting the 80% and 60-minute continuity tests without a qualifying verified display ID. Start with Gisborne (four GNS), Bonin (three JMA plus one UHSLC) and the two April 2014 Kirakira events (three and four AUSTC). El Salvador has four, some with unknown station IDs. Treat these as event/code pairs, not independent sites. Verify deployment dates, coordinates, aliases, datum, provider flags, sampling and rights before considering a provider-specific identity rule. Preserve the three-site gate.
- Kuril, January 15, 2009: the previously archived Wake A file covers 33.84% of the viewer window. Two other sites qualify (9416841, 9431647). We queried [NOAA CO-OPS](https://api.tidesandcurrents.noaa.gov/api/prod/) for station 1890000, January 14–17 GMT, metric STND. Within −6 to +30 hours from the catalog origin, the one-minute product has 2,148/2,160 usable bins and the six-minute product 360/360. Both pass coverage alone. At 358 common times, one-minute minus six-minute is −0.335 m median (−0.350 to −0.317). The six-minute file carries q=v; the preliminary minute data have no q flag. Check product history, reference levels and sensor processing. No offset correction, pooling, new station admission or onset inference.

## Independent calculation (option 3)

Across eight existing controls, the distance spread along the five-hour line is **388–2,047 km** (2007 Peru to 2011 Tōhoku). We used the 10th and 90th percentiles of source-to-segment-midpoint distances weighted by segment length on native lon/lat lines. WGS84 is an approximation; the source datum and exact model origins are not established. A circle centered on the catalog epicenter cannot faithfully reproduce these lines. This is neither a timing error nor a validation of a solver.

Next, outside the published-data app, test a depth-dependent travel-time solver using [NOAA’s long-wave relation](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/travel-time-maps), speed = √(g × ocean depth). Check [TTT licensing](https://tsunami.ioc.unesco.org/sites/default/files/medias/fichiers/2025/09/TTT_Info_sep2025.pdf) first. An independent spherical first-arrival solver with [ETOPO 2022](https://www.ncei.noaa.gov/products/etopo-global-relief-model) would be a new calculation, not an exact NOAA reproduction.

1. Freeze bathymetry version, units, sign, registration, wet cells, source uncertainty and time basis. Stop on an inland source without defensible source geometry.
2. Verify analytic constant-depth distances, dateline continuity, island barriers, disconnected basins and grid refinement. Assess sensitivity to depth resolution and source location.
3. Predefine comparisons on separate development controls. Compare elapsed hours at original contour coordinates, with length-weighted discrepancies by event and hour, invalid fractions and coastal sensitivity. Do not tune against all eight or use sealed outcomes. Gauge evidence needs separate onset definitions and reviewed sites.
4. Keep out of the atlas unless the published-only decision is explicitly reopened. No solver was fitted or run for the 41. No image-derived contours were created.

## Evidence

[Event audit](coverage.csv) · [Recovery priorities](recovery.csv) · [Map receipts](static-map-receipts.csv) · [Wake products](wake-screen.csv) · [Geometry controls](spread.csv). Raw data remain local. Source references in these tables do not grant redistribution rights.
