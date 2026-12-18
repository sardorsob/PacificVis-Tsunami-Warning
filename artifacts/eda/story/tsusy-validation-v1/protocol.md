# Can the 33 historical model fields share the atlas clock?

This is a retrospective check of the [33 available files](../animation-recovery-v1/native-grids.csv)
for the 41 development events without published contours. The other eight
missing files do not enter the results. Freeze the inventory SHA-256
`f2cda572d3a7faa475b53ca61be90997f3ad381d57bca57b70e84d63b45e5ce3`
and the local atlas index `app/demo-public/data/events.json` SHA-256
`1ec0d8ad3e4f570c87a6c681ae067ecc57ca16ca15e22cdd911df95a81985986`.
Use only development identifiers and their source metadata. There is no fit,
selection on outcomes, observation comparison, warning-time estimate or test-set use.

## Admission rule

Count events that meet **all** conditions, not maps that render. Require:

1. Unique matching catalog event, time basis, coordinates, source parameters
   and checked product identity. An earthquake scenario must not stand for an
   unresolved sequence, nonseismic source or unverified historical mechanism.
2. Product-specific units, simulation start, arrival criterion, processing
   lineage, horizontal datum, signed relief and vertical datum, and mask conventions. Inspect missing, infinite,
   zero and finite cells separately. Flag isolated zeros (no finite cell among
   eight neighbors, longitude periodic only) and remote early values; never
   change the data to force plausibility. Inspect the minimum positive value beyond 500 km as a counterexample search, not a pass criterion. A minimum need not be the epicenter.
3. Scientifically compatible evidence of timing fidelity for the stated use.
   Computation-to-computation checks alone cannot establish that condition.
4. Confirmed permission for the intended use and a separate reviewed atlas
   release. The existing descriptive release prohibits model output. An
   unresolved condition means hold, even with excellent numerical agreement.

## Fixed diagnostic, not an accuracy test

Assume **only for sensitivity testing** that each native TTT unit is an hour
from the earthquake. Do not estimate a clock shift. Compare to the existing
[spherical fast-marching calculation](../bathymetry-refinement-v1/protocol.md)
on pinned 6′ and 10′ GEBCO grids. Treat them as different discretizations,
not independent observations. Depth sources can share underlying surveys.
Use the containing pixel of the atlas epicenter; do not relocate a dry or
missing seed. Hold the four compound cases identified in the
[earlier screen](../pacific-coverage-v1/models.csv) and the 1998 Papua New
Guinea slump case out of the point-source calculation. Keep every event in
the accounting, even when no comparison can be calculated.

Sample each field at the centers of 1° cells over all longitudes, 60° S to
60° N (43,200 locations per event). Use the nearest native cell, periodic
longitude, ties resolved toward east/north for GEBCO. Native IH samples lie off tie boundaries on this lattice. Never search for a
nearby wet value. Use common finite support where both references are within
24 hours inclusive. Record counts before and after requiring finite nonnegative
IH values. Also count IH values outside that reference support. Do not censor
a later IH value to reduce disagreement.

For each event separately report unweighted grid-point medians of signed
IH minus 6′ and absolute differences, 90th percentile absolute difference,
and on exactly the same points, absolute discrepancies with 10′, between
6′ and 10′, and against a 4,000 m constant-depth great-circle ruler
(speed √(9.81 × 4000) m/s, ignores land). No area interpretation, pooling,
independence of pixels or confidence interval. Do not convert differences to
a passing tolerance. Keep the actual denominators and empty strata.

Partition by distance first (<500 km from epicenter), then shallow (<200 m
depth on either grid), deep (both ≥2,000 m), then intermediate. Also report
the overlapping northern Australia diagnostic (120–150° E, 25–8° S) separately.
Differences may reflect the source, coastal routing, adjacent-cell choice,
mask, time definition or numerical method. No causal attribution from these
checks. Nearshore use requires finer independent evidence.
