# Haida Gwaii: search for published travel times

**28 October 2012 UTC · usp000juhz · source check 16 December 2026.** The atlas already has records at 38 stations. I could not recover a matching, machine-readable arrival field from the public routes below. The negative result is limited to these routes.

| Source checked | Result | Consequence |
|---|---|---|
| [NOAA PMEL event](https://nctr.pmel.noaa.gov/queencharlotte20121027/) | October 27 local label; 03:04:08 UTC on October 28, 52.788° N, 132.101° W. The [MOST figure](https://nctr.pmel.noaa.gov/queencharlotte20121027/images/publish/f20121027_max.png) encodes maximum amplitude in color and calculated time as black lines. Alternate PNG and movie are also graphics. | Do not read color as travel time or treat model comparisons as first arrivals. |
| [NTWC event](https://www.tsunami.gov/previous.events/?p=10-28-12) | The [time map](https://www.tsunami.gov/previous.events/10-28-12/Images/ttvumcl1uw-03.jpg) is a JPEG. Its printed origin is 03:04:10, 1.18 s after the app catalog. Station-day files are discrete readings. | Do not force its origin or source location to match PMEL. |
| [NCEI contour service](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer?f=json) | HTTP 503 on JSON retry. No corresponding date in the checked October 31 snapshot. | Service availability is unresolved; retry before declaring an archive gap. |
| [PMEL propagation database](https://nctr.pmel.noaa.gov/propagation-database.html) | Earthquake scenarios are unit sources, not this event's combined time field. | A reconstruction needs separate inputs, method and verification. |

I checked both event-page HTML responses for travel-time links and native grid or vector file references (NetCDF, GMT grid, TIFF, KML/KMZ, Shapefile and GeoJSON). Neither exposed an identified native arrival field. This is not a recursive inventory of every NOAA system. [The archived receipt](../contour-coverage/2026-12-16__1704__contour-coverage__84125d5/static-map-receipts.csv) identifies the exact JPEG bytes. If direct access becomes available, request the native times or timed contours, source geometry and version, time zero, CRS, registration, units, missing-cell convention and reuse terms together. No correspondence was sent. No new layer was accepted.
