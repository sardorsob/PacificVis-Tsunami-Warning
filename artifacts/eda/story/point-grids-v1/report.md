# Four earthquake-only comparisons

**46 of 49 events have a local travel-time comparison.** The other three have
[regional wave comparisons](../regional-wave-v1/report.md). The [travel-time event
table](events.csv) separates the 40 events with standard pairs, two component
experiments at Adak and Gizo, and four point experiments here. Of 196 standard
pairs, 154 remain eligible. All 49 original animations retain their clocks.

In the local atlas, select the event and choose **Compare point grids**.
The difference view shows the full absolute gap. Select ETOPO or GEBCO
to inspect time on a separate ten-minute slider. The lens reports both
travel times at the same location. Exit returns to the paused animation.

| USGS point and UTC origin | What the point leaves out | Display pixels with estimates |
|---|---|---:|
| Atico, 2001-06-23 20:33:14.130 | [Distributed rupture and SASZ reconstruction](../sasz-v1/report.md) | 848,170 |
| Manokwari, 2009-01-03 19:43:50.650 | Second shock 2 h 49 min 49.640 s later | 777,289 |
| Sola, 2009-10-07 22:03:14.470 | Stronger later shock 15 min 36.770 s later | 796,003 |
| Aitape, 1998-07-17 08:49:13.280 | [Delayed slump](../aitape-source-v1/report.md) and local runup | 761,505 |

The [shock chronology](../compound-source-v1/report.md) and [retained fields](../recovery-support-v1/support.json)
define the points. Neither a sequence nor an earthquake plus a slide is represented
by its first shock. These are grid sensitivity experiments. Do not infer local
timing, forecast skill or available warning time.

## Which pixels appear

The same catalog coordinates fall in the same wet, Pacific-connected 2′ cell
on ETOPO2v2c and filtered GEBCO 2025. The [existing travel-time method](../grid-alternatives-v1/report.md)
uses four neighbors and wraps longitude. We require open, connected receivers
on both fine grids and GEBCO 6′, both fine times within 30 hours and a gap
of at most 60 minutes. Gray pixels have no displayed estimate.

At Aitape and Sola, the original ETOPO 2′ versus GEBCO 6′ check applies too.
It excludes another 679 and 827 pixels respectively. At Atico and Manokwari
the coarse source is dry (+73 and +26 m), so that timing check is unavailable.
GEBCO 6′ only checks receiver geography there. We never shift the source
or assign it a coarse travel time. All four maps have a separate local route
and [index](index.json). No public release or observational validation is implied.

## Remaining three

Tocopilla, Hojancha and Haida Gwaii lack a wet source pair at 2′. Their
[offshore experiments](../grid-review-v1/report.md) produce samples at
specific locations, not global travel-time maps. The [longer Tocopilla
experiment](../tocopilla-long-v1/report.md) keeps that distinction.

## Reproduce

Use the pinned raw relief and the original recovery-support-v1/first fields.
Run the following from the checkout with fresh output paths. Compare the
generated index and table to the files here. The local server checks the
index and each binary before serving files from data/interim/point-grids-v1/first.
No binary belongs in the production build.

```sh
python -m scripts.story.point_grids --out data/interim/point-grids-v1/replay
python -m scripts.story.point_review --folder data/interim/point-grids-v1/replay --out /tmp/point-review
python -m pytest tests/story/test_point_recovery.py
```
