# Which inputs could explain the northern Australia discrepancy?

This is a retrospective sensitivity test of the [earlier finding](../bathymetry-refinement-v1/report.md), not a reconstruction of NOAA software, an observed-arrival test or an operational product. The two events were selected because their modeled 30-hour contours were unusually early near the Gulf of Carpentaria.

## Source evidence

[NOAA's travel-time map documentation](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/travel-time-maps) describes TTT software, historical-database epicenters and 2-arcminute relief. The [Samoa layer](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer/14) and [Solomon Islands layer](https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer/18) identify geographic linework and hour labels. The archived metadata does not establish the exact grid edition or registration, source pixel, shifts, minimum depth, treatment of land or contour smoothing. The [coastal locations service](https://gis.ngdc.noaa.gov/arcgis/rest/services/web_mercator/ttt_coastal_locations/MapServer) names ETOPO2 but is a different product.

Compare two independently archived catalog positions for each earthquake. The [source audit](sources.csv) checks NOAA NCEI events 4440 and 5476 against cached USGS identities and app origins and checks the original ArcGIS attributes against the layer metadata. The catalog records are not a log of TTT settings. Times below are elapsed since origin, not UTC timestamps; changing coordinates does not shift the clock.

| Event | USGS lon, lat | NCEI lon, lat | Separation | NCEI minus USGS time |
|---|---|---|---:|---:|
| Samoa 2009 | −172.095, −15.489 | −172.095, −15.489 | 0 km | −0.09 s |
| Santa Cruz 2013 | 165.114, −10.799 | 165.114, −10.766 | 3.67 km | −0.03 s |

Both pairs fall in the same 6′ cells. Only Santa Cruz changes 2′ cell, moving one row north. All source cells are wet.

## Relief

The candidate is NOAA National Geophysical Data Center's [ETOPO2v2c (2006)](https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2/ETOPO2v2-2006/ETOPO2v2c/ETOPO2v2c_ReadMe.txt). Save [the little-endian ZIP](https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2/ETOPO2v2-2006/ETOPO2v2c/raw_binary/ETOPO2v2c_i2_LSB.zip) unchanged as `data/raw/etopo/ETOPO2v2c_i2_LSB.zip`. Retrieved 16 December 2026, SHA-256 `cff5e7344e251c29f0ccd51ef86128658c4194e806090687575cc3efe085a664`. Read 10,800 × 5,400 signed 16-bit elevations in metres, north first, −32768 missing. Reverse rows for ascending latitude; use pixel centers one arcminute inside each edge. Treat axes as geographic lon/lat; do not infer survey precision or identical vertical datums. Compare to the [6′ GMT GEBCO 2025 grid](../bathymetry-refinement-v1/protocol.md). This comparison jointly changes depth product, sampling, filtering, coastlines and source-pixel offsets.

## Fixed contrasts

- Use the earlier spherical fast-marching solver and unchanged native line samples with length weights. Negative finite relief is wet. No relocation, floor or fitted delay. Verify the original 6′ individual event-hour results. Compare both catalog locations on each grid first, collapsing identical source pixels.
- Then keep the USGS point fixed. Compare native connections with a deliberately closed Torres Strait, **not** an assertion about NOAA. In the first pixel column east of 142.5° E, block wet pixels with centers in [−12°,−8°). Require dry land caps, no other changes and loss of the four-neighbor connection between the [two fixed endpoints in both test boxes](../bathymetry-refinement-v1/protocol.md). Recompute globally; other routes remain available. Fail on any newly reachable cell or acceleration greater than 10⁻⁵ s. Separate lost support from delay.
- Measure changes in calculated time before interpreting agreement with NOAA. Report own support and matched finite segments, using the same subsegments across alternatives. Compare hours 1–30, the original hour-30 box [130,150) × [−20,−10), and an early Pacific control [170,200) × [−35,5) at hours 1–10 in 0–360° longitude. Differences are calculated minus published, or alternative minus baseline as labeled. No weighting by the number of events in a region.

## Replay

Use the locked project Python environment. Set SOURCE to the primary checkout containing the pinned raw and normalized event and contour archives; keep the relief grids in the current checkout. Choose unused output paths.

```sh
python -m scripts.story.audit_noaa_sources --source-root "$SOURCE" --output sources-replay.csv
```
