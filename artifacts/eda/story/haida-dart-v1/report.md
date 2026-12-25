# Haida Gwaii DART records, 28 October 2012 UTC
See the [recovered pressure comparison](../regional-qc-v1/report.md) for
four matched instruments and the limits on interpreting their records.

Both station-years have an uninterrupted one-minute series for the hour before
the catalog earthquake and the next 90 minutes. **Neither record qualifies
as an independent check of the three existing offshore probes.** [NOAA’s
account](https://nctr.pmel.noaa.gov/queencharlotte20121027/) identifies 46419
as the source-fitting record. The use of 46404 in any other source selection
or tuning has not been established. Its location lies 735 km from the nearest
original probe and 0.8525° north of the southern grid boundary of the original study. The
[extended regional model](../regional-wave-v1/report.md) adds a probe at
46404 and moves the southern boundary to 31° N. That solves the spatial
mismatch for the new scenario only.

| Historical NOAA deployment | Inventory position | Nearest original probe | Source role |
| --- | --- | ---: | --- |
| [46404_20121007to20150308](https://www.ngdc.noaa.gov/hazard/dart/deployments/46404/) | 45.85250° N, 128.78000° W | 735.368 km | Candidate only |
| [46419_20120613to20150307](https://www.ngdc.noaa.gov/hazard/dart/deployments/46419/) | 48.76861° N, 129.62683° W | 412.966 km | Fitted, excluded |

The two positions are the only Pacific deployment groups strictly inside the
217–237° E, 45–61° N rectangle and strictly spanning both endpoint dates
in the [frozen NOAA inventory](https://www.ngdc.noaa.gov/hazard/json/dart_inventory.json).
The historical coordinates agree with NOAA's deployment pages. Annual files
identify a station by filename. They have no position or instrument serial
column. The date-only inventory does not certify clock offsets or drift. Its
46419 low-resolution class describes the deployment archive. The [NDBC annual
telemetry](https://www.ndbc.noaa.gov/data/historical/dart/) contains several
measurement types at both buoys.

## Clock and sampling checks

We used catalog origin **2012-10-28 03:04:08.820 UTC**, retaining the fractional
second. The screen spans 02:04:08.820 inclusive to 04:34:08.820 exclusive.
Model elapsed zero is a hypothetical source assumption. The original solver
traces end at 1,440 s. The additional telemetry provides coverage context only.

Each station contributed 176 rows at 162 UTC timestamps. The 60 prior and 90
subsequent one-minute values bracket origin at −8.82 and +51.18 seconds.
All 150 nominal UTC minute slots have a unique numeric value. All six
post-origin 15-minute rows carry 9999.000 missing flags. The 16 short-period
rows span 03:07:30–03:11:15 at 46404 and 03:06:15–03:10:00 at 46419.
The ends of those bursts mark data coverage only. The 15-second and
one-minute series overlap at four numeric UTC times per station. All four
pairs differ, with maximum absolute differences of 0.089 m and 0.429 m
respectively. Sampling support differs by mode. These differences do not
establish a clock fault or tsunami onset.

See the [per-mode support](windows.csv) and [checksums and overlap checks](audit.json).
Cadence uses the [NDBC measurement definitions](https://cdn.ioos.noaa.gov/media/2017/12/ndbc_measurement_descriptions_units.pdf#page=7).
Numeric validity excludes nonfinite values and the 9999 sentinel. It is not
sample-level provider QC. Reported water-column height in metres contains
background variation. We did not pool modes, fill gaps, correct the tide,
calibrate a baseline, assign an onset or estimate an arrival error.

For local reproduction, run `.venv/bin/python -B -m scripts.story.haida_dart --out /private/tmp/haida-recheck`
from this checkout with retained inputs and a new destination. The inventory
and station-years are identified in the [Tocopilla input receipt](../tocopilla-long-v1/sources.json)
and [regional NOAA receipt](../regional-dart-v1/receipt.json). Units are
water-column metres. Deployment datum and redistribution terms remain
unconfirmed. No station trace is included for distribution.
