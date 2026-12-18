# Can the atlas show these 33 animations on its historical clock?

**Not yet.** All 33 IH-Tsusy files match the intended catalog events and
reproduce their preview images. None establishes what instant starts the
clock or what surface change counts as arrival. The animations show modeled
timing fields, not measured waves, wave heights or inundation. Keep them in
the local research viewer. The [atlas release](../../../releases/story-reported-times-v1.json)
also prohibits displaying model output. We added no atlas layers.

[Admission by event](admission.csv) · [Fixed protocol](protocol.md) ·
[Provider evidence and questions](lineage.md) · [Original coverage](../animation-recovery-v1/report.md)

## What could be checked

The review covers the 33 retrieved grids from 41 development events lacking
contours, not the eight unretrieved files or the eight atlas events already
with contours. We did not score observations, compare station times, adjust
the clock, use reserved events or fit a model. The [ledger](admission.csv)
reproduces a decision for this set of hashes only. New evidence needs a new
review, not a change to one flag.

| Diagnostic status | Events | Reason |
| --- | ---: | --- |
| Matched numerical comparison | 24 | Both reference grids have a wet source cell. |
| Multiple sources | 4 | Adak, Manokwari, Sola and Gizo: a single point does not resolve the sequence. |
| Additional mechanism | 1 | At Aitape a [possible delayed slump](https://nctr.pmel.noaa.gov/PNG/Upng/Davies020411/) is not represented by the earthquake alone. |
| Dry or missing source cell | 4 | Peru 2001, Tocopilla and Hojancha on both grids; Nemuro on 10′. We did not move the source. |

These are mutually exclusive reasons for including or withholding a numerical
comparison, not evidence that 24 historical reconstructions are valid.

## Why near-source agreement is not enough

Assume for this calculation only that TTT is in hours from the earthquake.
The median signed difference from the 6′ fast-marching reference was positive
for all 24 events, ranging from **+9.25 to +31.86 minutes**. Near the source
the typical difference was close to zero. This is not evidence for a fixed
clock correction. Source extent, the arrival criterion, routing, masks and
solver differences remain possible explanations.

Each timing column below is the median of **24 event summaries** in minutes.
Positive means later in IH. P90 is the event's 90th percentile of absolute
differences, then summarized across events. Counts are event–location pairs,
not an area fraction, independent trials or station readings.

| Matched sample | Pairs | Signed vs 6′ | Absolute vs 6′ | P90 vs 6′ | Absolute vs 10′ | 6′ vs 10′ absolute |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All | 456,548 | +15.56 | 15.58 | 36.54 | 11.95 | 2.69 |
| Within 500 km | 1,606 | −0.01 | 0.88 | 2.96 | 1.23 | 0.74 |
| Farther, shallow | 15,985 | +15.73 | 15.79 | 41.40 | 11.67 | 7.85 |
| Farther, intermediate | 29,971 | +12.63 | 12.63 | 32.68 | 7.81 | 4.36 |
| Farther, deep | 408,986 | +15.03 | 15.03 | 36.64 | 12.06 | 2.47 |
| Northern Australia (overlaps) | 3,585 | +13.48 | 13.48 | 42.21 | 9.21 | 6.57 |

The [six rows per event](timing.csv) include 616,991 locations across events
where both references gave times within 24 hours. Of those, 160,443 lacked
a finite nonnegative IH sample. Conversely, 2,000 usable IH samples lacked
joint reference support. Most pairs are deep water. The unfiltered shallow
lattice count includes dry land by construction; **only matched wet points**
enter its timing estimates. Unknown means not calculated, not zero.
The constant-depth 4,000 m ruler gave a median absolute discrepancy of
34.10 minutes overall. Beating that land-blind ruler does not validate
historical timing. Both references use GEBCO relief and are not independent
observations.

## What the viewer can conceal

[Native checks](sources.csv) found 41,153,409 positive samples, 176 exact
zeros, 62,638,483 NaNs and 9,432 negative infinities. The last two states
are not interchangeable evidence of land or missing observations. There
were no finite negatives or positive infinities. The cell nearest the
epicenter was positive for 25 events, zero for five and NaN for three.
For Hojancha the nearest exact zero is about 6,996 km away. Do not use
the minimum to infer the origin or silently remove zeros.

The [pixel audit](pixels.csv) reproduced 48,246,000 decoded grayscale
values. Of 152 native zeros with no finite neighbor, 99 were not sampled.
The land fill fully covers 51 of the other 53 pixel footprints. Two are
partly covered at the same location (row 685, column 1261, zero-based)
in Tocopilla and Southern East Pacific Rise. That is geometric coverage,
not a browser visibility test. A clean-looking map can hide an unresolved
data convention.

## A matching earthquake is not a verified rupture

In a supplementary [source comparison](mechanisms.csv), all 33 catalog
entries match six tensor components and one nodal plane within the same
archived USGS product (116 tensor products inspected). Thirty match literally. Bonin Islands, Isangel
and Kermadec Islands require a full-turn change of rake convention
(for example, 304° equals −56°). The [USGS explanation of finite faults](https://earthquake.usgs.gov/data/finitefault/)
describes why two possible planes do not identify which one slipped.
Matches can reflect shared inputs, not independent confirmation.

The same archive contains 27 finite-fault products for 26 events. Of those, 25
provide all three model angles. The following examples compare strike, dip
and rake in degrees with a single-segment model. Strike and rake differences
use the shorter angular distance. These are component differences, not a
single measure of orientation or a test of physical correctness.

| Event | IH angles | Other plane in same solution | Finite-fault angles | Absolute gaps: IH / other |
| --- | --- | --- | --- | --- |
| Tasman Sea | 251, 88, −158 | 161, 68, 358 | 163, 69, 16.31 | 88, 19, 174.31 / 2, 1, 18.31 |
| Bonin Islands | 345, 57, −56 | 113, 45, −131 | 116.32, 40.35, 236.32 | 131.32, 16.65, 67.68 / 3.32, 4.65, 7.32 |
| Chiniak | 165.59, 79.98, 163.65 | 258.51, 73.9, 10.43 | 258, 69, 4 | 92.41, 10.98, 159.65 / 0.51, 4.90, 6.43 |

For these cases, ask which rupture the simulation used. Do not swap planes
or attribute the timing differences to that choice. A finite-fault solution
is itself a model. Neither catalog proves the actual simulated displacement.

## What would change the decision?

Start with the [clock, mask, input and permission questions](lineage.md).
If resolved, predefine a separate validation against independent,
time-referenced offshore measurements with compatible arrival definitions,
instrument and deployment checks, uncertainty and explicit acceptance criteria.
Do not tune these fields against the atlas's reported times. Obtain a
separate scientific and display release before changing the atlas.

Sulangan and Haida Gwaii are useful contrasting checks, not approvals.
Sulangan has no isolated zero, but its 50 near-source pairs have a 0.48 min
median absolute discrepancy and a 43.63 min P90. Haida Gwaii has one
isolated zero about 6,791 km away, even though the nearest zero is within
14 km. Its 66 near-source pairs give 1.04 min and 6.59 min respectively.
A low median or a plausible minimum would miss those cases.

## Reproduction

Use the repository Python environment from the project root. Set `OUT` to a
new empty directory and `USGS` to the archived `data/raw/usgs/screen-v1`
directory with its SHA-256 sidecars. For the full offline replay, retain the
[pinned IH catalog and grids](../animation-recovery-v1/native-grids.csv)
under `data/raw/ih-tsusy-v1`, the indexed demo data, and both pinned
`data/raw/gebco/earth_gebco_{06,10}m_p.grd` grids. No raw grids are shipped.
The pixel check pins the generated HTML and land path. The mechanisms check
uses the reviewed sources table and records every product, not one per event.

```sh
python -m scripts.story.validate_tsusy_sources --output "$OUT/sources.csv"
python -m scripts.story.check_tsusy_encoding --output "$OUT/encoding.csv"
python -m scripts.story.check_tsusy_timing --output "$OUT/timing.csv"
python -m scripts.story.preview_tsusy --output "$OUT/player"
python -m scripts.story.check_tsusy_pixels --player "$OUT/player" --output "$OUT/pixels.csv"
python -m scripts.story.check_tsusy_mechanisms --usgs "$USGS" --output "$OUT/mechanisms.csv"
python -m scripts.story.assess_tsusy --review "$OUT" --output "$OUT/admission.csv"
```

Compare all six tables with this directory. The ledger checks the four
original diagnostic tables and the release policy. The supplementary
mechanism review cannot promote a grid. To reproduce just the ledger from
tracked tables, omit `--review`. The tests under `tests/story/test_*tsusy*.py`
use synthetic inputs and retained evidence; they do not replace the raw replay.
