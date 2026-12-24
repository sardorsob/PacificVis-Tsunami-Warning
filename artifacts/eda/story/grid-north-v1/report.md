# What changes if the start moves north?

Gisborne and the [seven other original comparisons](../grid-sensitivity-v1/eight-events.md)
now have a third local option. In **Compare grids**, select **Starting cell**
and then **Difference**. Color shows direction, not size. Lens A gives the
local reading. Exit to return to the original snapshot.

Of 11,696,000 display records across eight events, 6,253,777 passed the
display checks. In 5,959,618 of those the nonzero change was less than a
minute. These are counts of displayed pixels across maps, not independent
observations, a fraction of the ocean, or a measure of forecast accuracy.

At the same elapsed zero, the alternative starts exactly one ETOPO2v2c
2′ cell north (3.706 km between centers), not at a corrected epicentre.
Both estimates use the [same solver and masks](../grid-scenarios-v1/report.md).
The original ETOPO–GEBCO pair must pass the open-water and one-hour
agreement checks. Both selected times must be within 30 hours and differ
by at most one hour. Screening favors agreement. The sign and sub-minute
flag use unrounded seconds. Hidden values are not zero travel time.

## Reproduce locally

With the [original eight inputs and outputs](../grid-sensitivity-v1/eight-events.md)
in place, set `GRID_ROOT` to the root containing both pinned relief files
under `data/raw`. Use a fresh destination:

```sh
.venv/bin/python -m scripts.story.build_grid_north --grid-root "$GRID_ROOT" --out data/interim/grid-north-v1/replay
cmp data/interim/grid-north-v1/replay/index.json artifacts/eda/story/grid-north-v1/index.json
```

The [index](index.json) identifies both starting cells and hashes for each
field and payload. Only matching `<id>.source.bin` files in the ignored
`data/interim/scale-v1/approved` directory can be served by the local samples
server after restart. The original grid pairs and clocks are unchanged.
No raw model arrays are included here.
