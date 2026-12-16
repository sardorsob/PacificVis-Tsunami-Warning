# Subtracting the predicted tide

For the seven stations, 2,129 of 2,520 possible six-minute slots yielded an exact observation–prediction pair. **35 of 42 six-hour blocks** passed the minimum of 54 pairs. Six pre-event blocks could serve as baselines for 29 post-event comparisons.

[Station summary](residuals.csv) · [Six-hour blocks](residual-windows.csv) · [Prediction receipts](prediction-receipts.csv)

We subtracted the [NOAA harmonic tide prediction](https://api.tidesandcurrents.noaa.gov/api/prod/) from the six-minute water level at the same station, UTC time, metre unit and MLLW reference. The prediction request identifies the station; the response need not repeat its ID. Unlike a daily high–low table, these predictions have matching timestamps. We required unique finite values, verified levels and all four [provider flags](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html) clear. No smoothing or filling. Starting six hours before each origin, each of six adjacent half-open blocks contains 60 possible slots.

- Midway had 360 measured values but every one exceeded at least one flag criterion. All six blocks remain blank. A flag does not prove an instrument error.
- Kawaihae had only 33 eligible pairs from +6 to +12 hours. The other five blocks passed.
- In the 29 supported comparisons, the change in median residual relative to the pre-event block ranged from −6.5 to +3.7 cm. Change in unscaled median absolute deviation ranged from −0.75 to +1.5 cm.

These statistics describe the center and variability of the non-tidal remainder. The baseline is short and the windows start at earthquake origin, not wave arrival. Weather, prediction errors, instrument effects and other processes can remain. A flagged interval may also include physically important extremes. **No peak, onset or tsunami amplitude was inferred.** Check the flagged samples and longer background records before any onset study.

Replay from the worktree after the [seven-station audit](alternates.md). For a new capture only, run `python -m scripts.story.fetch_pacific_windows --fetch --predictions`. For offline replay, use `python -m scripts.story.audit_pacific_residuals --source-root . --output-dir /tmp/residual-replay` with a new destination. Captured 16 December 2026.
