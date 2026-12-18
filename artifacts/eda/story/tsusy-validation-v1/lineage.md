# What does an IH-Tsusy arrival value mean?

The evidence supports **hours as a working hypothesis**. It does not establish
a common zero, a specific arrival criterion or permission to publish the
33 retrieved fields. This review concerns the [pinned files](../animation-recovery-v1/native-grids.csv)
on 17 December 2026, not every version of the service.

## Evidence from the provider

The [IHCantabria presentation, slide 11](https://www.waveworkshop.org/conferences/2025/Presentations/NN4_Presentation_CoastalHazards_DavidGalanPerez.pdf#page=11)
labels an arrival map in hours. The [TSUSY paper, §§2.4–6](https://nhess.copernicus.org/articles/26/2415/2026/)
describes an 8′ calculation based on GEBCO 2023. Its maximum-height analysis
does not validate the downloaded travel times. Neither a wetting depth nor
a cutoff for tsunami occurrence defines when a particular cell first registers
an arrival. The computational grid described in the paper (4,127 × 1,165)
also differs from the 2,700 × 1,165 export. That difference alone does not
identify a crop, shift or interpolation.

All [33 native variables](sources.csv) are named TTT, ordered longitude then
latitude and stored in binary64 without a units attribute. The catalog
earthquake timestamps agree with Europe/Madrid wall time when converted
from UTC. That checks the join, not the start of each calculation.

## Why the upstream solver is insufficient

One public Tsunami-HySEA revision [initializes a simulation clock](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/ShallowWater.cu#L243)
and [registers the first strict crossing](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/Metrics.cu#L44-L75)
of a configured absolute change from the initial surface. Its
[serializer](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/netcdf_kernel.cu#L111-L125) writes −1 for unreached
cells or scaled time in [seconds](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/ShallowWater.cu#L448).
It defines [binary32 arrival_times in latitude–longitude order](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/netcdf.cu#L195-L205)
and [records the threshold](https://github.com/edanya-uma/Tsunami-HySEA/blob/cae114dda7f308408b0f47773c6d5092f1abb080/src/GPU/netcdf.cu#L382-L383).
We cannot establish that this revision or any example threshold produced
these files.

An exploratory check after source review tested one narrow explanation:
promote those binary32 seconds to binary64, then divide by 3,600 without
any other change. Multiplying the stored positives back by 3,600 leaves
only **37 of 41,153,409** within one nanosecond of a binary32 second value.
Each event has counterexamples. This generous tolerance covers binary64
roundoff at these magnitudes. Zeros are uninformative here. The
[per-event counts](encoding.csv) exclude that simple conversion, not hours,
a different solver version or a more complex export. They do not tell us
how the files were processed.

## What to confirm before a new evaluation

1. Request the per-run solver and export versions, time unit, start relative
   to the rupture, threshold, reference surface, sampling interval and treatment
   of multiple shocks. Confirm which fault and displacement inputs actually ran.
2. Ask for the coordinate and vertical references, relief sign, registration,
   transformation from computation to export, wet mask and meanings of NaN,
   negative infinity and isolated zeros. Include the Costa Rica example in
   [sources.csv](sources.csv).
3. Confirm separate terms for local research display, publishing derived
   animations and serving the underlying values, with attribution and version.
   [Access to the historical database](https://ihcantabria.com/en/specialized-software/ihtsusy/)
   is not an explicit data redistribution grant. The
   [website notice](https://ihcantabria.com/aviso-legal/) concerns the portal;
   its applicability to these exports is unresolved. The article's license
   alone does not settle this question.
