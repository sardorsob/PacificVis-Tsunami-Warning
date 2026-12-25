# Pacific tsunami atlas query tools

This code-only preview contains a local reader, a command line interface and
an optional Model Context Protocol (MCP) server. It contains no observations,
simulations, web app, dependency installation or Git history.

From the preview root on macOS or Linux, use Python 3.12 or 3.13:

```sh
python -m scripts.story.query_dataset --help
python -m scripts.story.query_dataset describe
```

Help works without third-party packages. The second command should report
a missing snapshot and exit with status 1 in this preview. The reader only
accepts pinned local copies under `data/processed/story-dataset-v2/`
(106 events) or `data/processed/story-dataset-v1/` (49 events). The default
is v2. Use `python -m scripts.story.query_dataset --dataset v1 describe`
to replay v1. Missing or changed files stop the query. The reader never
fetches or rebuilds data.

The optional server (`python -m scripts.story.atlas_mcp`) needs that same
snapshot and the Python MCP SDK (tested with 1.30.0). It serves read-only
queries over standard input and output. Append `--dataset v1` to the server command for v1. Use only a trusted local client
and model: a client can forward results elsewhere.

A reported arrival is not a verified physical onset. A difference from an
estimate is not warning lead time. These tools are for historical analysis,
not emergency guidance. This preview grants no data or code license.
