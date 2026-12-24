# Compound earthquake sequences: chronology and component sensitivity

Historical sequence attribution remains unresolved in four cases. This analysis checks eight catalog components listed in the held contour-screen rows. Two hypothetical point experiments use the individually attributed NOAA event sources: Adak Mw 7.9 and Gizo Mw 7.1. Neither experiment represents its entire sequence or resolves the provenance of an archived map, station arrival, or waveform. Existing historical atlas playback is unchanged.

## What is attributable?

| Held sequence | Catalog components in time order (UTC, on the event date) | Evidence and unresolved question |
|---|---|---|
| Adak, 1996-06-10 | `usp0007jcu` 04:03:35.480 (Mwc 7.9); `usp0007jfz` 15:24:56.000 (Mwc 7.3), +11 h 21 min 20.520 s | [NOAA NCTR](https://nctr.pmel.noaa.gov/andreanov960610.html) names the 04:03 Mw 7.9 source and describes tide-gauge and bottom-pressure records. Its origin is 04:03:36 at 51.593°N, 177.588°W, +0.520 s relative to the retained USGS origin at 51.564°N, 177.632°W. This does not independently attribute any later-shock arrivals. |
| Manokwari, 2009-01-03 | `usp000gs2d` 19:43:50.650 (Mwc 7.7); `usp000gs3t` 22:33:40.290 (Mwc 7.4), +2 h 49 min 49.640 s | [Fujii, Satake and Nishimae](https://link.springer.com/article/10.1007/s00024-010-0220-z) modeled the first shock from tsunami waveforms. They did not fit a second source because the later phases overlap. The historical static-map link is not assigned to either component. |
| Sola, 2009-10-07 | `usp000h2g9` 22:03:14.470 (Mww 7.7); `usp000h2gd` 22:18:51.240 (Mwc 7.8), +15 min 36.770 s | [NOAA NCTR](https://nctr.pmel.noaa.gov/vanuatu20091007/) distinguishes two tsunamis using DART 55012. Its inversion indicated a stronger second source and its MOST calculation included both. Do not substitute a single epicenter for that result or assume the archive link has the same scope. |
| Gizo, 2010-01-03 | `usp000h5nd` 21:48:02.870 (Mwc 6.6); `usp000h5np` 22:36:25.640 (Mwc 7.1), +48 min 22.770 s | [NOAA NCTR](https://nctr.pmel.noaa.gov/solomon20100103/) names the 22:36 Mw 7.1 event, citing DART 55023/55012 and Honiara. Its origin is 22:36:28 at 8.800°S, 157.370°E, +2.360 s relative to the retained USGS origin at 8.783°S, 157.354°E. It does not separately attribute the 21:48 component or identify the archived map's sequence scope. |

The catalog times and coordinates are those of the pinned USGS snapshots, not replacements for the clocks in NOAA or the paper. The four pairs reproduce the compound screen's component list; they are not a complete catalog of surrounding seismicity. The [receipt](receipt.json) records exact source identities, coordinates, depth, magnitude types and hashes. It also identifies matching local USGS finite-fault products for Adak Mw 7.9, Manokwari Mw 7.7 and Sola Mw 7.7. Those products were not solver inputs and do not independently establish water displacement, generation chronology or arrival attribution.

## What did the point experiments show?

The first Manokwari component has a dry GEBCO 6′ source cell; the second Manokwari and earlier Gizo components have dry native ETOPO 2′ source cells. All three have mixed aligned 3×3 blocks. A wet north cell does not repair an ineligible reference. The other five components have wet original-grid seeds, wet immediate north neighbors and all-wet aligned 3×3 blocks. Adak Mw 7.9 and Gizo Mw 7.1 are modeled because their NOAA event accounts each attribute the tsunami to one named component. NOAA also names both Sola components and distinguishes them in its inversion, but models their contributions together in the same sequence. This experiment does not isolate those contributions for individual map or station attribution.

For each modeled component, the zero time is its own exact USGS origin. The reference is a fixed ETOPO 2′ point; alternatives are the catalog cell in GEBCO 6′, the aligned all-wet area-weighted ETOPO 6′ block, and the immediate ETOPO 2′ cell one row north (about 3.7 km). The existing four-neighbor fast-marching solver uses periodic longitude; no start was moved to rescue dry, missing, mixed, or disconnected support. These calculations use no NGDC/NTWC contour values, IH simulation times, finite-fault source fields or observed arrival times.

| Component | Alternative | Common finite geographic strata | Area-weighted mean absolute gap | Area-weighted p90 absolute gap |
|---|---|---:|---:|---:|
| Adak Mw 7.9 | Product | 42,401 | 7.255 min | 12.955 min |
| Adak Mw 7.9 | Scale | 42,145 | 8.955 min | 16.108 min |
| Adak Mw 7.9 | North start | 42,539 | 0.907 min | 0.925 min |
| Gizo Mw 7.1 | Product | 42,401 | 9.485 min | 14.804 min |
| Gizo Mw 7.1 | Scale | 42,145 | 10.750 min | 19.371 min |
| Gizo Mw 7.1 | North start | 42,539 | 0.769 min | 0.778 min |

These are unfiltered model-to-model differences at coincident geographic probes, weighted by spherical stratum area, including late and coastal finite estimates. The three comparisons have different support; their differences do not assign causes or measure error. In a separate projected-pixel calculation, the original ETOPO–GEBCO comparison and the selected pair must both be open-water estimates within 60 minutes of one another, and both selected estimates must be at most 30 hours. Those counts are not areas and do not change replay eligibility. No observations were matched, no waveforms combined and no warning times inferred.

## Reproduce locally

From the primary checkout with the pinned USGS snapshots, G2 finite-fault manifest, contour audit and existing Python environment, run with the read-only relief checkout and a new ignored output directory:

```sh
.venv/bin/python -B -m scripts.story.build_compound_source \
  --grid-root /path/to/pinned/relief/checkout \
  --out data/interim/compound-source-v1/fresh-run
```

The run receipt records separate checksums for the eight full elapsed-second arrays. Arrays stay local; only the aggregate receipt is retained here. This is sensitivity evidence, not a publication, operational product, or promotion of any held historical replay.
