# Pacific Tsunami Atlas for Railway

Use **Pacific-Arcade-Railway-v4.zip** for the Arcade demo. The ZIP is a
local build artifact under `artifacts/generated/arcade-ui-v4/`. Git does
not include the ZIP or its required private build inputs.

Extract it into an empty directory. Use **only that directory** or the
matching `artifacts/generated/arcade-ui-v4/package/` as the build context.
It contains `Dockerfile`, `.dockerignore`, `railway.toml`, `server.mjs`,
`checksums.json` and `public/`. Keep the research checkout, `app/dist`,
the parent directory and local station files private.

The reviewed v4 ZIP has 224 files and SHA-256
`787424703b6f56fef955b34cd132793d84caa2f029a599d2556762ab61f47f7c`.
The [Arcade Dockerfile](../../app/arcade-railway/Dockerfile) gives the
unprivileged Node process read access even after restrictive extraction.
Versions through v3 can fail to start after extraction on Unix.

To check v4 locally, run these commands from the extracted directory.

```sh
docker build -t pacific-arcade:v4 .
docker run --rm --read-only -e PORT=9274 -p 127.0.0.1:4413:9274 pacific-arcade:v4
```

Open [the atlas](http://127.0.0.1:4413/) and check that
[/health](http://127.0.0.1:4413/health) returns `ok`. Railway supplies
`PORT` when hosting the service. Local verification does not publish it.

## Scope

| Event family | Events | Interactive maps |
| --- | ---: | ---: |
| Standard | 40 | 154 standard pairs, 40 fine and two coastal alternatives |
| Single component | 2 | Eight pairs for individual shocks |
| Earthquake only | 4 | Four point-source pairs |
| Regional bathymetry | 3 | Three depth comparisons only |

All 49 locations can be explored. **46 have modeled travel times.**
Haida Gwaii, Hojancha and Tocopilla show depths on the common wet portion
of two local grids. Those grids can include disconnected bodies of water.
They provide no wave or arrival information. See the
[regional review](regional-reuse.md) for restrictions on the full edition.

The package contains no archived player, observed arrival times, original
station traces, SIFT inputs, regional simulations, published contours,
paper data, source snapshots, private logs, Git history or local dependencies.
The public page gives source credits and limitations with each edition.
Local review of these derivatives does not license the full project.

## Input and display contract

- Use [USGS ComCat](https://earthquake.usgs.gov/fdsnws/event/1/query?format=csv&starttime=1996-06-01&endtime=2018-09-01&minmagnitude=6.5&orderby=time-asc)
  as retrieved on 31 October 2026. Retain the USGS event ID, earthquake
  origin in UTC and longitude/latitude in degrees from the US location
  provider, plus project place labels. Omit magnitudes, station records
  and third-party products. See [USGS credits](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits).
- Use the [pinned historical ETOPO2v2c and GEBCO 2025 products](regional-reuse.md).
  GEBCO 6′ was accessed 16 December 2026 and the [2′ tiles](../../artifacts/eda/story/fine-relief-v1/tiles.json)
  on 24 December. The common vertical datum is unknown. The regional depth
  crops are 600 × 420 cells at 2′, north up. Depth in meters is positive
  downward. Grid differences are calculated on common water cells only.
- The travel comparison export verifies 14 index files and all 208
  calculation hashes. Each public image samples even rows and columns
  of the 1,720 × 850 display grid. The 860 × 425 grid uses Equal Earth,
  central meridian 160° W, WGS84, north up and 40 km projected spacing.
  Coordinates for inspection round to 0.01°. The [existing screens](../../artifacts/eda/story/point-grids-v1/report.md)
  remain in force. Hidden values are not zero. Differences use whole
  seconds rounded up separately on each grid. Sub-second distinctions
  can disappear. Zoom does not increase spatial resolution.
- Each gzip-compressed binary starts with a byte per pixel for status.
  Only status zero admits values. Two little-endian unsigned 16-bit depth
  planes or two byte-separated first-difference planes of 32-bit travel
  seconds follow. Gzip is decoded by the server or browser. A separate
  signed 16-bit coordinate file was part of the earlier reference build.
  Do not use the atlas for operational decisions, navigation or safety.

## Rebuild and check the historical reference

The following commands reproduce the earlier standalone reference in
`app/railway/`. Its screened fields are inputs to the Arcade build.
The reference has a different interface. Use the v4 package above for hosting.

From the full local checkout with the approved inputs and project Python
environment, choose new paths. Both commands refuse to replace outputs.

```sh
python -m scripts.story.railway_atlas --out artifacts/generated/atlas-review
python -m scripts.story.seal_railway artifacts/generated/atlas-review artifacts/generated/atlas-review.zip
```

The second command checks the exact reviewed root and public file set
before creating the ZIP. Any changed asset, runtime, file count, compressor
output or link requires review. Do not update the pins to silence an
unexpected difference. The first candidate has 221 files. Its ZIP SHA-256 is
`9e74727a9bac2dff82212307fdab9d8a9299bbe473afe4f47bbea3d26e46ad7d`.

Extract into an empty directory. With Node 24.18.0, run
`node server.mjs` there and open http://127.0.0.1:8080. No install,
database, credentials or access to the checkout is needed. The health
endpoint is `/health`. To check a running local instance from the checkout,
run `node app/scripts/check-railway.mjs http://127.0.0.1:8080 --all`
with Playwright available. Use `--mobile` for WebKit.
