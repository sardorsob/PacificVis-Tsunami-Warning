# How unusual were the six-hour water levels?

For [seven short exports](../pacific-observations-v1/alternates.md) and seven registry candidates for Chiniak, we matched NOAA [water levels and tide predictions](https://api.tidesandcurrents.noaa.gov/api/prod/) at six-minute UTC timestamps in metres relative to MLLW. These are new station queries, not repairs to the short exports. [Request log](background-receipts.csv) · [Station results](background.csv) · [Blocks](blocks.csv).

The strict comparison requires verified, clear observations and at least 54 of 60 matches per origin-relative block. We required 24 of 28 preceding six-hour blocks before comparing the five following blocks. All 42 overlapping strict blocks reproduced the earlier results. Thirteen of 14 station–event pairs passed the baseline rule. Station 1619910 failed all 33 blocks under strict screening. Retaining verified flagged values separately gives support in all 462 blocks; this sensitivity check does not clear those flags.

Of 70 post-origin blocks, 64 were comparable. Two medians and six unscaled median absolute deviations (MADs) fell outside their own preceding ranges. All 35 Chiniak medians stayed inside; two MADs exceeded their previous maxima. Values within 1e−12 m of a boundary count as equal to avoid floating-point artifacts.

These ranges describe one week of serial data, not independent replicates or prediction intervals. Six-hour summaries may hide short waves. Neither a departure nor its absence establishes a tsunami arrival. No interpolation, datum adjustment or station substitution.

Replay from the repository root with the saved raw files: `python -m scripts.story.check_residual_background --output-dir /tmp/background-replay` (new destination).
