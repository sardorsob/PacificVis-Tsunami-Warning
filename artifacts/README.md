# Atlas evidence

Start with the [viewer guide](../app/src/demos/README.md) for local setup and
the [source inventory and reuse audit](../docs/data-sources.md) for source
versions, providers, and release restrictions.

| Location | What it contains |
| --- | --- |
| [provenance/](provenance/) | Source contracts and acquisition ledgers. The historical `paper-source-manifest*` files record source assets, not models. |
| [logs/runs/](logs/runs/) | Portable records of acquisition, normalization, and analysis. |
| [eda/shared/](eda/shared/), [eda/missingness/](eda/missingness/) | Shared Tōhoku data-quality and missingness evidence. |
| [eda/story/](eda/story/) | Atlas coverage, exploratory diagnostics, and checks of published, simulated, and calculated map layers. |
| [releases/](releases/) | Review and integrity restrictions for internal descriptive exports; not permission to publish source data. |

For the atlas map, see the [event census](eda/story/replay-coverage-v1/report.md),
[calculation and limits](eda/story/travel-time-v1/report.md), and the two
grid-comparison runs ([eight calculated-map events](eda/story/grid-sensitivity-v1/eight-events.md)
and [32 additional events](eda/story/grid-scenarios-v1/report.md)).

A portable run records its producing command and Git revision, source IDs and
input/output checksums, units and spatial or time references where relevant, and
review disposition. Earlier story atlas runs include preliminary storyboard
figures and an atlas manifest; they are not inputs to the served app.
Keep accepted evidence unchanged at its recorded path. Replay with pinned
inputs in a fresh output directory. Raw files, generated data, and local
MLflow records stay outside Git. A receipt identifies those inputs; it does
not replace them or establish rights to redistribute them.
