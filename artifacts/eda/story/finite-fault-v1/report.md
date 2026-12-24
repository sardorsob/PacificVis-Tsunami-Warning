# Earthquake source files for seven Pacific events

All 21 files in the [USGS inventory](manifest.csv) matched the advertised
size and SHA-256: three files for each of seven reviewed earthquake products.
They describe modeled fault slip and ground motion, not the movement of
water. No file here establishes a tsunami arrival.

The [format checks](verification.json) cover two representations of the same
1,995 subfaults and 2,800 surface samples. A shared slip pattern does not
make the files interchangeable. Model coordinates, timing or moment values
can differ. Use each file's own geometry. The northern row of each surface
file is offset, and some Adak longitudes extend west of −180°. Never reshape
the 400 points per file into a regular grid solely from their count.

The [USGS product description](https://earthquake.usgs.gov/data/finitefault/)
and [historical database](https://doi.org/10.5066/F7MS3QZH) identify
predicted surface displacement. The newer writer linked in the format checks
is evidence about conventions, not a header for these older files. The
vertical interpretation of column six is provisional. Unknown datums,
units and sign conventions limit its use here to conditional comparisons of
file values. Ground displacement is not initial water height. Three of the
products describe individual earthquakes in sequences, not entire sequences.

## Check or recover the inputs

From the project root, with the pinned USGS event metadata and its checksum
sidecars under `data/raw/usgs/screen-v1`, run:

```sh
.venv/bin/python -m scripts.story.finite_fault
```

Add `--download` to request missing files from the reviewed USGS URLs.
The raw files and download receipts stay under the ignored
`data/raw/usgs/finite-fault-v1`. Regenerating the inventory uses local
retrieval timestamps. Compare provider hashes, not retrieval dates, across
independent downloads. A passing inventory is not a distribution approval.
