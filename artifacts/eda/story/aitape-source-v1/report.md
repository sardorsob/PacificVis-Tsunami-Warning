# Aitape, 17 July 1998: earthquake and delayed slump

**Hold a physical replay.** The observations and marine surveys support a two-source interpretation, but do not uniquely fix the slump's onset or wave field. Neither a second epicentre seed nor a rigid time shift of the earthquake wave would represent slump generation.

## What the sources establish

- **Earthquake:** the atlas's [USGS event usp0008rpa](https://earthquake.usgs.gov/earthquakes/eventpage/usp0008rpa/executive) starts on 17 July 1998 at 08:49:13.280 UTC (141.926° E, 2.961° S). [Tappin et al. (2008), pp. 244–245, §3 and Fig. 1](https://nhess.copernicus.org/articles/8/243/2008/nhess-8-243-2008.pdf#page=2) discuss the earthquake as a plausible source of a far-field signal, but find that their earthquake source does not explain the extreme localized runup. The September 2002 [Aitape earthquake, usp000bbpf](https://earthquake.usgs.gov/earthquakes/eventpage/usp000bbpf/executive), is unrelated to this audit.
- **Slump C:** the marine surveys locate a young slump within the offshore Amphitheatre. Its published centroid is 142.2582° E, 2.8791° S, about 38 km from the catalog epicentre; this is not the centroid of a documented signed deformation grid. Tappin et al. estimate a footprint about 4.2 km wide by 4.5 km long, ~750 m thick and ~6.4 km³, with 1,420 m initial water depth over its middle. They also tested displacing the modeled tsunami trough 2 and 4 km downslope and found sensitivity to its position. [Tappin et al., p. 247, §§4–5; p. 255, §6.4.1; Fig. 6](https://nhess.copernicus.org/articles/8/243/2008/nhess-8-243-2008.pdf#page=5).
- **Motion and detection:** the paper associates the inferred source-time marker around 09:02 UTC with a small seismic event and the seismoacoustic T-phase records. For modeling, it puts the marker near mid-motion rather than timing the start from a direct observation. Its revised motion has an initial acceleration of 0.47 m/s², peak speed ~15 m/s around 50 s, and ~100 s total duration, with the mass center advancing ~980 m toward azimuth 349°. Their generation model supplies both a free-surface shape and horizontal velocities at characteristic time 32 s to FUNWAVE. They refined their propagation/inundation grid to ~50 m and found that the dispersive and non-dispersive versions behaved differently in the near field. They previously used a different ~4 km³ slump model; neither volume is a unique measurement of displaced water. [Tappin et al., p. 247, §5; pp. 253 and 257–259, §§6.3–6.5, Fig. 11](https://nhess.copernicus.org/articles/8/243/2008/nhess-8-243-2008.pdf#page=5).

## Timing and resolution

Holding the earthquake clock fixed, an illustrative 100 s slump centered on the nominal 09:02:00 marker starts at **09:01:10 UTC**, about **11 min 57 s** after the mainshock. Taking the reported ~45 s marker-time uncertainty as a simple sensitivity while holding the assumed midpoint and duration fixed gives onset times 09:00:25–09:01:55 UTC. These are neither an observed start time nor a confidence interval. The nominal 32 s transfer to the wave model falls at 09:01:42, and nominal motion ends at 09:02:50. All of these fall between the 10 and 20 minute snapshots on the mainshock clock if sampled at the [atlas travel-time comparison cadence](../travel-time-v1/report.md). A 100 s motion lasts one sixth of a ten-minute frame interval; the 32 s characteristic time is about one nineteenth. This comparison does not establish the existing IH playback's clock or output cadence. Snapshot cadence is not a solver time step.

The [Davies et al. witness and field reconstruction, abstract and §§4.4, 5.1](https://nctr.pmel.noaa.gov/PNG/Upng/Davies020411/) places first arrivals on parts of the affected coast around 09:00–09:08 UTC and at Aitape jetty around 09:14–09:15 UTC. The lower bound of the coastal witness range precedes the nominal slump onset, but does not establish that a wave arrived before the slump. Davies et al. question the association of the 09:02 marker with immediate wave initiation or suggest a closer, unmapped source. [Tappin et al., pp. 251–252, §6.2 and Fig. 5](https://nhess.copernicus.org/articles/8/243/2008/nhess-8-243-2008.pdf#page=9) interpret later timings in light of modeled differences between Malol, the sand spit and Aitape. The records differ by site and timing method, so the jetty accounts do not resolve the earlier coastal discrepancy. These are separate source, proxy marker and coastal observation clocks; none is a warning timestamp.

| Grid | Local cell spacing at the slump | Published width × length in local spacings |
| --- | ---: | ---: |
| 2′ | ~3.70 km | ~1.13 × 1.21 |
| 6′ | ~11.1 km | ~0.38 × 0.40 |
| Published 50 m propagation grid | 0.05 km | 84 × 90 |

The ratios compare lengths, not how many cells an oriented polygon intersects. The 980 m modeled displacement is only ~0.26 and ~0.09 local cell spacings at 2′ and 6′. Neither atlas grid can describe the moving source's shape. The study's finer grid is a reference for scale, not a universal sufficiency threshold.

## What would make a replay defensible?

Obtain or independently reconstruct a georeferenced slump geometry over event-relevant bathymetry, document bounds and datum, and use either a resolved moving-bottom model or checked initial water elevation **and** velocity fields. A separate earthquake deformation field, source-time alternatives, and a dispersive near-field model with grid and time convergence are needed before testing earthquake-only, slump-only, and combined scenarios against independently checked waveforms, runup and site-specific arrival accounts. This memo produces no wave, warning estimate, or display change.

[Machine-readable audit](results.json). From the repository root, regenerate and compare using:

```sh
.venv/bin/python -m scripts.story.aitape_source | cmp - artifacts/eda/story/aitape-source-v1/results.json
```
