# Pacific Tsunami Atlas for Railway

Use the standalone ZIP or the matching `artifacts/generated/pacific-atlas`
directory. Keep the full research checkout and `app/dist` private. The
ZIP opens at the service root, with a Dockerfile, Railway configuration,
Docker ignore rules, Node server, checksums and a public directory.
This is a candidate for review. Nothing in this workflow publishes it or
changes the repository data approval list.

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
  signed 16-bit coordinate file stores longitude then latitude in hundredths
  of a degree. No operational, navigation or safety use.

## Rebuild and check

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

For a later authorized Railway deployment, the extracted directory alone
is the build context. The [Dockerfile](https://docs.railway.com/builds/dockerfiles)
pins the official Node image and runs as an unprivileged user. Railway
supplies PORT. The container listens on all interfaces and the
[health check](https://docs.railway.com/deployments/healthchecks) runs
after asset verification. No domains, secrets, volumes or remote
configuration were created. Verify the actual container build and hosted
behavior before launch.
