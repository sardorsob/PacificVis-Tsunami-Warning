# Offshore sample support

The four dry-source cases remain held as physical scenarios. This audit asks whether sample coordinates from the archived USGS files fall in wet cells on both bathymetry grids. It does not find a replacement epicenter.

Each threshold selects by absolute column 6 divided by its absolute maximum over all 400 original samples, before any wet mask. Column 6 is a file value, not a verified physical variable. Counts are samples, not areas or observations.

| Event | Threshold | Selected | Both wet | Both wet across rounding variants |
| --- | ---: | ---: | ---: | ---: |
| Atico, Peru | 10% | 8 | 6 | 6–6 |
| Atico, Peru | 25% | 5 | 4 | 4–4 |
| Atico, Peru | 50% | 2 | 2 | 2–2 |
| Tocopilla, Chile | 10% | 38 | 11 | 11–11 |
| Tocopilla, Chile | 25% | 19 | 7 | 7–7 |
| Tocopilla, Chile | 50% | 7 | 0 | 0–0 |
| Hojancha, Costa Rica | 10% | 22 | 12 | 12–12 |
| Hojancha, Costa Rica | 25% | 9 | 7 | 7–7 |
| Hojancha, Costa Rica | 50% | 5 | 4 | 4–4 |
| Haida Gwaii, Canada | 10% | 8 | 6 | 6–6 |
| Haida Gwaii, Canada | 25% | 3 | 3 | 3–3 |
| Haida Gwaii, Canada | 50% | 2 | 2 | 2–2 |

The rounding range tests half the final printed coordinate digit on each axis. It does not bound unknown datum or offshore location error. Assignment uses containing cells on GEBCO 2025 (6′) and ETOPO2v2c (2′); no interpolation, relocation, reshaping, open-ocean connectivity or simulation was applied. A wet cell on these grids is not validation of the true shoreline.

See [the summary](summary.json) for source, registration and grid receipts. The per-sample CSV is local-only and Git-ignored.

From the primary checkout, run `.venv/bin/python -m scripts.story.offshore_source --grid-root /path/to/checkout/with/pinned/grids`. This reads cached USGS assets and grid files without downloading anything.
