# Protocol: can depth improve agreement with published fronts?

**Historical research only.** Neither a warning tool nor an observed-arrival test. Protocol set before the six evaluation runs. The two earliest published controls (Kurils, November 2006 and January 2007) are development checks; the remaining six are fixed comparisons: Peru 2007, Samoa 2009, Maule 2010, Tōhoku 2011, Santa Cruz 2013 and Illapel 2015. No fitted parameters. All eight had been seen in the earlier geometric screen. No reserved events or paper outcomes. No new time fields in the app.

## Relief and solver

[GEBCO Compilation Group (2025), GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29), via GMT 6.5.0, retrieved 16 December 2026. See [grid documentation](https://www.gebco.net/data-products-gridded-bathymetry-data/gebco2025-grid) and [terms](https://www.gebco.net/data-products/gridded-bathymetry/terms-of-use). Independent derived analysis, not endorsed by GEBCO, IHO or IOC. Not for navigation or safety at sea. NOAA ETOPO subset returned no payload; no ETOPO values used.

Download separately to data/raw/gebco in this checkout. Native pixel-centered geographical longitude and latitude in ascending degrees, WGS84 assumed, elevation positive up in metres, nominal mean sea level with heterogeneous shallow-water references. Reject changed hashes; −32768 is missing. The two GMT Gaussian-filtered products differ in both spacing and underlying smoothing, not purely numerical resolution:

| File | Full filter width | SHA-256 |
|---|---:|---|
| [earth_gebco_10m_p.grd](https://oceania.generic-mapping-tools.org/server/earth/earth_gebco/earth_gebco_10m_p.grd) | 52.4 km | 904cfa2d3571b6225262bc0b698eb2cb5ee3004dbb51fc3c421f9aa082143158 |
| [earth_gebco_20m_p.grd](https://oceania.generic-mapping-tools.org/server/earth/earth_gebco/earth_gebco_20m_p.grd) | 104.8 km | 37c37e01d146c8c587e706183cbdded4fb45a82ced13cdef381848e1e71f533d |

Wet cells have finite negative elevation. No void fill, deepening or channel carving. Source = containing pixel of the app catalog epicenter at elapsed time zero. Report center displacement; if dry, no substitute. No finite rupture. Latitude does not wrap. Edges between eight neighbors cross the longitude seam but diagonals require both side cells wet. Great-circle length (radius 6,371 km) times mean endpoint reciprocal speed gives edge seconds; shortest path sums them. Use [long-wave speed](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/travel-time-maps) √(9.81 × depth in m). The fixed directions create persistent angular bias; refining the grid cannot guarantee convergence. Filtered coastlines may erase barriers. No refraction beyond least-time routing, amplitude, tides, dispersion, run-up or inundation.

## Frozen comparisons

- Run variable depth and 4,000 m constant depth separately on each identical wet graph, plus an unrestricted direct great-circle 4,000 m ruler. Compare at hours 1–30 on the published native NOAA line parts, never the rendered paths. Verify raw and processed files. Subdivide each nonzero segment geodesically to ≤5 km, WGS84 approximation; use midpoint containing pixels, no cross-shore interpolation. Retain lengths as weights. Source product datum, origin equivalence and bathymetry version are not independently established.
- Report valid and total km for individual methods and their five-way intersection. For matched summaries use only the intersection, including an extra wet pixel adjacent to dry land subset at 10′. Report empty hours and dry/disconnected support as unavailable, not zero error. Within each event report signed mean (calculated minus published), mean absolute and weighted empirical p90 absolute difference in minutes. For the six comparisons give events equal weight and disclose exclusions. No post hoc threshold or release test.
- At 10′ repeat from the next cell north if wet; record failure otherwise. Compare at common valid targets with both shifted graph estimates. This is a directional perturbation, not an uncertainty interval. Report sensitivity between grids and compare the two baselines without choosing parameters from these results.
