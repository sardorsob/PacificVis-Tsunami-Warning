# Grid comparisons for coastal and complex sources

This snapshot predates the four [earthquake-only comparisons](../point-grids-v1/report.md). See the [latest coverage table](../regional-wave-v1/events.csv) for all 49 events across comparison types.

The 49 animations support **154 of 196 standard comparisons**. Of those
49 events, 37 have all four comparisons, three have two and nine have none.
The 13 local maps below answer different questions. They give two more events
an interactive experiment, bringing that count to 42 of 49.

A 90% target requires 177 standard pairs. Six coastal pairs lack a fully wet
6′ ETOPO start. Four more events lack a wet reference on at least one original
grid, which rules out another 16 pairs. Even granting all four comparisons to
every other event would give at most 174. That upper bound assumes unresolved
source and timing questions can be answered.

## What you can explore locally

| Event | Separate experiment | Area-weighted mean absolute gap |
|---|---|---:|
| Maule, 2010 | Fine grids 2′ / Coastal 4′ | 4.73 / 3.31 min |
| Lakatoro, 1999 | Fine grids 2′ | 2.39 min |
| Aitape, 2002 | Fine grids 2′ / Coastal 4′ | 3.41 / 6.34 min |

**Fine grids 2′** compares ETOPO2v2c with [GMT-filtered GEBCO 2025](../fine-relief-v1/tiles.json)
at the same cell center. GEBCO uses a 10.5 km Gaussian filter. The products
can differ in processing, depth, masks and ocean routes. A shared vertical
datum has not been established. **Coastal 4′** compares native ETOPO with
[area-weighted 2 × 2 blocks](../coastal-scale-v1/report.md). The block center
can shift. Lakatoro has only three wet cells in its block.

**Compare component grids** offers four comparisons each for the
[Adak and Gizo components](../compound-source-v1/report.md). Adak uses
usp0007jcu (1996-06-10 04:03:35.480 UTC) and Gizo uses usp000h5np
(2010-01-03 22:36:25.640 UTC). Each clock belongs to a single shock.
The starting-cell test alone deliberately shifts the ETOPO start one row
north. No start was moved to make a case eligible.

The [table](coverage.csv) summarizes B minus A across all common finite
probes, including late arrivals. Each 1° stratum contributes its spherical
area at one point 0.55° from its southwest corner. Sampling uses the
containing cell without interpolation. All three fine pairs have 42,445
common finite probes out of 64,800. The map additionally requires open paths
and agreement within 60 minutes on the original ETOPO 2′ and GEBCO 6′ check.
Both selected times must be within 30 hours and within 60 minutes of one
another. Gray means withheld. These gaps measure sensitivity. They cannot
establish accuracy or provide warning times. Published contours, IH-Tsusy
simulations and station reports keep their original meanings and clocks.

## What remains offline

The [source inventory and 12 contrasts](../recovery-support-v1/support.json)
cover 16 catalog locations across the 12 events with gaps. The solver uses
four connected neighbors and wraps longitude. We checked wet connectivity
to the open Pacific at 160° W, 0° and verified each calculated field against
its source's connected water cells. The following results use hypothetical
earthquake points only. None is a historical reconstruction.

* **Offshore sources.** Atico's 2′ starts are wet (−41 and −54 m), with a
  2.13 minute mean absolute gap. GEBCO 6′ places that start at +73 m.
  Tocopilla, Hojancha and Haida Gwaii still lack a wet pair at 2′.
  Of 400 [archived USGS sample locations](../offshore-source-v1/report.md)
  per event, 186, 161, 215 and 241 respectively connect to the Pacific on
  all four grids, in the order Atico, Tocopilla, Hojancha and Haida Gwaii.
  These are counts of coordinates. Units and sign of the sixth column remain
  unresolved. No sample was treated as an initial water displacement.
* **Multiple shocks.** The first Manokwari shock gives 3.19 minutes at 2′
  but starts at +26 m on GEBCO 6′. The two Sola shocks give 2.65 and 2.54
  minutes at 2′. The other three contrasts per shock compare native ETOPO
  with each 6′ product and the two 6′ products with each other. The Sola
  clocks start at 22:03:14.470 and 22:18:51.240 UTC on 2009-10-07.
  We neither combined the fields nor assigned historical reports to them.
* **[Aitape, 1998](../aitape-source-v1/report.md).** The earthquake alone
  gives 2.47 minutes at 2′ and 9.17 minutes between ETOPO 2′ and GEBCO 6′.
  A delayed slump needs independent timing, local relief, surface displacement
  and horizontal velocities. Shifting the earthquake clock cannot supply them.

NOAA lists DART-based unit sources for [Tocopilla](https://nctr.pmel.noaa.gov/chile20071114.html),
[Hojancha](https://nctr.pmel.noaa.gov/costarica20120905/) and
[Haida Gwaii](https://nctr.pmel.noaa.gov/queencharlotte20121027/).
Their coefficients alone cannot reproduce the historical geometry, time
reference or water fields. The [published catalog link](https://nctr.pmel.noaa.gov/propagation-database-access.html)
returned HTTP 404 on 2026-12-24. Any recovered offshore model would form
a separate scenario.

## Reproduce with local inputs

Use the project environment and the pinned inputs from the linked studies,
including retained coastal, component and original scenario fields, catalog
and sample files. Place the 18 unchanged JP2 tiles from the [manifest](../fine-relief-v1/tiles.json)
in data/raw/gebco/earth_gebco_02m_p/. Use fresh destinations.

```sh
python -m scripts.story.recovery_support --out data/interim/recovery-support-v1/replay
python -m scripts.story.build_grid_alternatives --output-root data/interim/grid-alternatives-v1/replay
```

Compare support.json with the inventory above. The second command mirrors
the project layout under replay. Compare its index and CSV to [index.json](index.json)
and [coverage.csv](coverage.csv). The index hashes retained NPY files including
headers. For the three freshly solved GEBCO 2′ arrays it hashes only the
5400 × 10800 little-endian float64 seconds in row-major order, south to north,
west to east. The development server reads only the approved local maps under
data/interim/grid-alternatives-v1/approved/ with matching hashes. Keep raw
inputs and binary maps local. This work grants no redistribution rights.
