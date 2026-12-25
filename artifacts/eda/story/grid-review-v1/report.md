# What the public data support

This snapshot predates the four [earthquake-only comparisons](../point-grids-v1/report.md). See the [latest coverage table](../regional-wave-v1/events.csv) for all 49 events across comparison types.

All 49 catalog events now have a numerical experiment. **Only 40 support
standard grid comparisons.** The remaining nine have narrower experiments
that isolate a shock, omit an unresolved source or use a hypothetical
distributed fault. None of these calculations establishes an observed
arrival or time available to issue a warning.

The [event table](events.csv) links each calculation to its catalog event.
Use the [inventory](../grid-inventory-v1/events.csv) for the original
playback, exact origins, evidence and exclusions. The [comparison table](../grid-inventory-v1/comparisons.csv)
accounts for all 196 standard slots before any additional experiments.

| Scope | Events | Availability |
|---|---:|---|
| Existing playback | 49 | 8 published contour sets, 33 IH-Tsusy model animations, 8 calculated layers |
| Standard comparisons | 40 | 37 complete and 3 partial, 154 of 196 pairs |
| Other interactive events | 2 | Adak and Gizo, single earthquake components only |
| Additional point experiments | 4 | Atico, Manokwari, Sola and Aitape (1998), offline |
| New distributed-source experiments | 3 | Tocopilla, Hojancha and Haida Gwaii, offline |

The first row includes all the other rows. Of the 42 withheld standard
pairs, 16 fail the native starting-cell check, six require a mixed coastal
block, 16 lack sequence attribution and four would omit the Aitape slump.
The [local inventory](../grid-inventory-v1/receipts.csv) checked 851 files.
For the 33 IH native grids it relies on earlier receipts. Public catalog
and THREDDS requests timed out on 24 December 2026. Keep the
[IH timing and release limits](../tsusy-validation-v1/lineage.md) in place.

## Matched 2′ relief

Across 40 events the median event-level mean absolute travel-time difference
was **2.82 minutes**, ranging from 1.87 at ‘Ohonua to 4.73 at Maule. The
[37 new maps](fine.json) and three [coastal comparisons](../grid-alternatives-v1/report.md)
are available locally under **Compare grids → Fine grids 2′**. For the 37
new maps, put the verified binary files in `data/interim/fine-coverage-v1/first/`
before starting the local samples server. The event table reports the
mean for this cohort only. Other point experiments remain in their own
[offline results](../recovery-support-v1/support.json).

Each calculation starts at the same 2′ cell center on ETOPO2v2c and
[filtered GEBCO 2025](../fine-relief-v1/tiles.json), using the same
four-neighbor spherical fast-marching method with longitude wrap. We
verified the new field's finite cells against independent ocean connectivity.
The signed difference is GEBCO minus ETOPO. Means weight the 42,445 common
finite probes by spherical area of their 1° strata, including late estimates.
The display separately applies the original native open-water and agreement
check and the selected pair's 30-hour horizon and 60-minute maximum gap.
Equal spacing leaves differences in filtering, bathymetry and connected
routes. The gap cannot tell us which product is more accurate.

## Offshore pilot

We kept catalog locations unchanged. NOAA lists the source coefficients
for [Tocopilla](https://nctr.pmel.noaa.gov/chile20071114.html),
[Hojancha](https://nctr.pmel.noaa.gov/costarica20120905/) and
[Haida Gwaii](https://nctr.pmel.noaa.gov/queencharlotte20121027/).
The [NOAA forecast report, Table 1](https://www.pmel.noaa.gov/pubs/PDF/spil3390/spil3390.pdf#page=21)
supports the Central–South America assignment of Z73. The present cs73z1
file has a 2009 history stamp. Matching the identifier cannot establish
that the original 2007 simulation used this exact version.

### Archived MOST model responses

The [public ComMIT service](https://sift.pmel.noaa.gov/ComMIT/compressed/)
returned three nested subsets for each of six units. We checked geometry
against the [catalog](https://sift.pmel.noaa.gov/ComMIT/compressed/info_sz.dat)
and checked the shared native cells and packed traces for agreement.
The retrieval windows are regional. The longitude limit clipped the east
side of Tocopilla's larger requests. Its outer edge still reaches 6.37 mm
of absolute deformation. Do not treat the bounding box as a zero boundary.

The [audit](../sift-pilot-v1/audit.json) uses a provisional decoder based on
[NOAA's compression method](https://www.pmel.noaa.gov/pubs/PDF/tolk3051/tolk3051.pdf#page=7).
Each inclusive byte interval holds signed second differences. The inferred
little-endian format uses two count bytes and one width byte. Half-byte
pairs use a signed high nibble then the low nibble minus eight. Double
cumulative sums restore quantized amplitudes in steps of 0.001 cm.
Independent scalar decoding recovered the same peak magnitudes and record
counts. An official decoder comparison is still needed.

The largest subsets contain 2,775 stored traces and 2,049 missing cells.
All 2,350 directly stored initial samples with a matching deformation node
agreed with negative deformation converted to centimeters within half a
quantization step. Four other coincident nodes start later. Of 970 short
records, 950 end at nonzero amplitude. We leave every omitted interval
unknown. The 60-second sample coordinates carry no historical UTC alignment.

For a sensitivity check we combined signed unit amplitudes using the listed
weights, assuming simultaneous initiation and linear superposition. We
required every sample from index 0 through 25 at the same output coordinates
in every contributing unit. The resulting counts were 330 of 330 shared
traces at Tocopilla, 326 of 328 at Hojancha and 559 of 562 at Haida Gwaii.
These are local response samples. Threshold crossings can reflect deformation
at the sample itself. They do not establish coastal arrivals.

### Independent GeoClaw experiments

The [GeoClaw runs](../sift-wave-v1/) use the same rectangles but assign
hypothetical slip in meters equal to each coefficient. A one-second linear
ramp applies simultaneous vertical Okada deformation. The [unit check](../sift-pilot-v1/forcing.json)
compares this source formulation at 1 m slip against negative NOAA grid
deformation on native nodes at least 20 m deep. Unweighted correlations
ranged from 0.982 to 0.999, yet maximum pointwise differences reached
9.59 cm. Keep the two model families separate.

Each case has three offshore probes. We tested mesh spacing (4′ vs 2′ using
the same ETOPO2v2c input), relief (GEBCO vs ETOPO at 2′), and time stepping
(half vs baseline Courant target at 2′). All four runs per event use the
same fault, domain and probe coordinates. The solver ran 25 minutes.
We compared the first 25 one-minute samples through minute 24.
A probe passes only when both 1 and 5 cm absolute thresholds are reached
in both runs within 60 seconds of one another and the maximum trace gap
divided by the larger of 1 cm and the reference peak is at most 0.20.
This is a numerical sensitivity screen without observational validation.

| Event | Mesh passes | Relief passes | Time-step passes |
|---|---:|---:|---:|
| Tocopilla | 1/3 | 1/3 | 1/3 |
| Hojancha | 0/3 | 0/3 | 0/3 |
| Haida Gwaii | 3/3 | 2/3 | 3/3 |

At Tocopilla both meshes first reached 1 cm at minutes 5, 9 and 13
respectively. Only the first probe reached 5 cm. Hojancha stayed below
5 cm at all three probes. Haida Gwaii's third relief comparison reached
0.20056, just over the fixed limit. Early crossings, missing thresholds,
limited duration and extrapolating boundaries preclude claims of complete
travel-time maps or convergence. Independent gauges and source chronology
remain necessary. No published contour or station report was adjusted.
The edge_max_abs_m diagnostic refers to the padded forcing file perimeter,
roughly 0.5° beyond the solver domain. It cannot diagnose reflections.

The [2001 Atico event page](https://nctr.pmel.noaa.gov/peru_pmel.html) lists
a15, a16 and b16. The same row numbers in the present Central–South America
catalog are north of the equator, far from Peru. The [Atico follow-up](../sasz-v1/report.md)
uses the historical SASZ table and tests an independent USGS rupture.
Both remain offline and separate from the earlier point study. The
[station audit](../offshore-observations-v1/events.csv) covers all four
regional pilots. None has an independent arrival validation.

## Reproduce locally

Use the project environment and the earlier retained inputs, including the
[coastal and component files](../grid-alternatives-v1/report.md). Place the
[19 exact NOAA inputs](../sift-pilot-v1/inputs.json) in data/raw/sift-pilot-v1/.
Preserve originals and check hashes. A service revision may require a new
inventory. Keep raw inputs, solver files and binary maps local. Run from
the project root with fresh output paths.

```sh
python -m scripts.story.grid_inventory --out data/interim/inventory-replay
python -m scripts.story.sift_pilot > /tmp/sift-audit-replay.json
python -m scripts.story.fine_coverage --out data/interim/fine-coverage-v1/replay
python -m scripts.story.coverage_review --folder data/interim/fine-coverage-v1/replay --out data/interim/review-replay
```

Compare the tables and JSON to the linked results. Fine GEBCO field hashes
cover row-major float64 seconds, south to north and west to east. Retained
field hashes include the NPY header. The payload digest covers the full
1720 × 850 array of 14-byte records. With the [pinned Clawpack build](../travel-time-v1/gisborne-pilot.md)
on PYTHONPATH and CLAW set, run the following in the project environment.
The solver and source hashes must match. A new build needs separate review.

```sh
python -m scripts.story.sift_forcing > /tmp/sift-forcing-replay.json
python - <<'PY'
from pathlib import Path
import os
from scripts.story.sift_wave import SCENARIOS, run_case

solver = Path(os.environ["CLAW"]) / "geoclaw/examples/tsunami/chile2010/xgeoclaw"
for case in SCENARIOS:
    for variant in ("resolution", "product", "time"):
        run_case(case, solver, Path.cwd(), Path.cwd() / "data/interim/wave-replay", variant)
PY
```
