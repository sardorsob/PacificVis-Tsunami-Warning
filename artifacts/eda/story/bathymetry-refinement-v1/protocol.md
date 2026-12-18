# Does finer relief improve agreement near northern Australia?

This retrospective experiment compares models, not recorded arrivals. It is not an operational forecast or a navigation product. The [original protocol](../coverage-expansion-v1/protocol.md) and its results remain fixed. The late contours motivated this follow-up; no events here are new blind tests.

## Relief inputs

Use the original 10′ grid and these two additional [GMT products](https://remote-datasets.readthedocs.io/en/latest/earth-gebco.html) from the [GEBCO Compilation Group (2025), GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29), retrieved 16 December 2026. Save each file unchanged in data/raw/gebco. [Terms](https://www.gebco.net/data-products/gridded-bathymetry/terms-of-use); independent analysis, no GEBCO, IHO or IOC endorsement.

| File | Extent | SHA-256 |
|---|---|---|
| [earth_gebco_06m_p.grd](https://oceania.generic-mapping-tools.org/server/earth/earth_gebco/earth_gebco_06m_p.grd) | Global, 3,600 × 1,800 | 88045b5a43f8306230bfefe366c8728ee3253185d820168b1973e6af2995f4f2 |
| [S30E120.earth_gebco_01m_p.jp2](https://oceania.generic-mapping-tools.org/server/earth/earth_gebco/earth_gebco_01m_p/S30E120.earth_gebco_01m_p.jp2) | 120–150° E, 30–0° S, 1,800 × 1,800 | cb4d2e454260c675b861d62fe2a4b108af10b8014bc9bbfe648831a7b0abe6ed |

Pixel centers in geographic degrees, WGS84 assumed, signed elevation in metres, nominal mean sea level. Shallow-water vertical references and survey coverage vary. Check the signed 16-bit tile against the global relief before interpreting it. The 10′ and 6′ files use 52.4 and 31.5 km full-width Gaussian filters. Changing grids changes depths, source offsets and land masks together. Spacing is not survey accuracy.

## Global comparison

Keep the eight historical inputs, two Kuril development checks separate from six repeat comparisons, and reuse the original source cells **by containing-pixel rule** on each grid. Use finite negative elevations only. No minimum depth, relocation, void filling, prescribed channel, fitted time shift or event-specific adjustment.

- Compare the original eight-direction shortest-path rule (D8) and first-order [fast marching](https://doi.org/10.1073/pnas.93.4.1591) at both 10′ and 6′. Both use [long-wave speed](https://www.ncei.noaa.gov/products/natural-hazards/tsunamis-earthquakes-volcanoes/tsunamis/travel-time-maps) √(9.81 × depth) in m/s. D8 uses endpoint-average slowness, great-circle steps and no corner cutting. Fast marching solves the eikonal equation using target-cell slowness and the least accepted neighbor on each axis. Use the causal two-axis solution or a one-axis update. Distances are R Δφ and R cos(φ) Δλ in radians with R = 6,371 km. Wrap longitude only, no connections across poles. Solver contrasts include the change in slowness sampling.
- Require constant-depth spherical distance, oblique refinement, seam, barrier, varying-depth and baseline parity checks. Pilot the finer grid before the six comparisons. Match individual 10′ D8 counts and length-weighted statistics against the original hourly table to 10⁻⁶ in reported units. Stop on a mismatch.
- Use the original ≤5 km geodesic subdivisions and midpoint lengths at hours 1–30. Report individual support and the intersection of all four methods. Compare signed (calculated minus published), absolute mean and absolute 90th percentile in minutes, length-weighted within event. Give comparable events equal weight. Report paired solver, grid and interaction contrasts on this new intersection only. Keep missing results distinct from zero. Separately examine hour 30 at 130 ≤ longitude < 150, −20 ≤ latitude < −10, selected after the original run.

## Torres Strait diagnostic

At 10′, 6′ and 1′, use the containing pixels for (140.25° E, 10.25° S) and (143.75° E, 10.25° S). Compare west-to-east local times and the deepest threshold that still connects both points through four-neighbor wet pixels. Report wet fraction and endpoint offsets. Test [140,144) × [−11,−9) and the larger [139,145) × [−12,−8) in degrees. No wrapping or travel outside each box. These artificial crossings test local sensitivity, not the path taken from any earthquake. Do not splice local times into the global solution.

Neither method accounts for a finite rupture, wave amplitude, tides, dispersion or inundation. Agreement with a published contour is not validation against observations. Do not replace archived fields or infer warning times.
