# Which atlas files can be shared?

**Keep the sample build local.** Its 374 files include station records,
published contours, arrival reports and bundled assets. Public access to one
input cannot settle rights to a composite. The checks below cover the
24 December 2026 local snapshot. No data files were added to the
[project approval list](redistribution.json).

## Bathymetry and offshore experiments

| Input | Evidence and scope | Conditions for reuse |
| --- | --- | --- |
| ETOPO2v2c, cell-centred 2006 ZIP | [NCEI record 301](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ngdc.mgg.dem%3A301) identifies US copyright status and disclaims warranty. | US reuse supported. Cite NOAA National Geophysical Data Center (2006), [2-minute Gridded Global Relief Data (ETOPO2) v2](https://doi.org/10.7289/V5J1012Q), NOAA NCEI, accessed 16 December 2026. This superseded edition supports reproduction. |
| GEBCO 2025 via GMT, global 6′ grid and 18 filtered 2′ tiles | [Grid terms](https://www.gebco.net/data-products/gridded-bathymetry/terms-of-use) allow distribution, adaptation and commercial applications. | Credit [GEBCO Compilation Group (2025), GEBCO 2025 Grid](https://doi.org/10.5285/37c52e96-24ea-67ce-e063-7086abc05f29). Describe the GMT filtering, resolution, processing and independent modeling. Avoid any implication of official status or endorsement by GEBCO, IHO or IOC. Exclude navigation and safety-at-sea use. |
| Recovered NOAA pressure values | The [four deployment receipts](../../artifacts/eda/story/regional-qc-v1/audit.json) identify NWS/NDBC as creator and NCEI as publisher. [NWS terms](https://www.weather.gov/disclaimer) support reuse of NWS material absent a specific exception. | Use attributed aggregate comparisons. Cite NOAA (2005), [Deep-Ocean Assessment and Reporting of Tsunamis](https://doi.org/10.7289/V5F18WNS), NOAA NCEI, accessed 24 December 2026. Identify the station, deployment, QC and harmonic tide removal. Retain caveats, identify modifications and avoid claims of ownership or endorsement. Keep the original files local. An access statement alone grants no separate license. |
| Candidate SIFT unit geometry and slips | [Catalogue](https://sift.pmel.noaa.gov/ComMIT/compressed/info_sz.dat) and [event sources](../../artifacts/eda/story/regional-wave-v1/report.md). The [ComMIT and MOST notice](https://nctr.pmel.noaa.gov/license-disclaimer.html) restricts redistribution of the software. The simulations use GeoClaw. | No ComMIT or MOST software is included. The notice does not settle the standalone catalogue, contributions or derivative field terms. Confirm those with PMEL before distributing the regional fields. Avoid bundling the catalogue or source grids. |

The local check verifies 32 dependencies by digest. These include 20 relief
files, eight pressure and metadata files, the unit catalogue and three
paired map files. No exact copy of a checked dependency occurred among
the sample files. This test cannot detect all transformed or embedded copies.
Review earthquake suppliers and any additional assets separately for the
46 travel comparisons. Credit only the actual producer of each product.

## Exposure in the sample build

The sample build writes under `app/dist/samples`. Serving the parent
directory after building the samples can expose 364 data files containing
55,271,864 bytes, even if the landing page never links to them. The normal
build and the samples have separate entry points. Use a clean, explicitly
selected production artifact and review embedded JavaScript and artwork.
This review did not inspect a deployed Railway service.

| Record family | Verified local lineage | Disposition |
| --- | --- | --- |
| 13 multi-event bundles | 251 compressed station files, 503,683 rows, 277 source snapshots. All station IDs link through their bundle manifests to the paper ledger and matching source hashes. | Retain the descriptive-use restrictions. No inferred arrival or warning-time claims. |
| Direct CO-OPS | 209 [preliminary one-minute products](https://api.tidesandcurrents.noaa.gov/api/prod/) and 20 six-minute products bearing [verified quality flags](https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html). | Preserve [CO-OPS cautions](https://tidesandcurrents.noaa.gov/disclaimers.html), dates, datum, station ownership and product status. Confirm partner contributions before public release. |
| Historical archive | The remaining 22 station files combine 48 snapshots with NOS headers. Delivery notes identify 38 one-minute and four six-minute GOES files, two 15-second NTWC files and four unspecified. | Archive access does not establish contributor rights. Confirm original terms where delivery and authorship remain ambiguous. |
| Separate Tōhoku demonstration | Ten station JSON files including Saipan and Valparaíso, outside the 251 above. | Confirm originator terms for each station. The [IOC facility disclaimer](https://www.ioc-sealevelmonitoring.org/disclaimer.php) describes unverified supplier data. Keep mixed records out of public exports. |
| Map layers and reports | Published contour layers, original reports, separate map artwork and encoded data. | Confirm [layer authorship and terms](story-map-layers.md#sources-and-terms) with NCEI where missing. Preserve distinctions among published contours, reports and independently modeled fields. |

## Reproduce the scope

After the local sample build, run
`python -m scripts.story.regional_reuse --out /tmp/atlas-review.json`
with the original caches available and a fresh output path. The receipt
contains per-file hashes and source IDs. Keep it local. The check verifies
source bytes and declared station rows without deciding legal eligibility.
Review any new build again. For committed files run
`python -m scripts.release_inventory HEAD`. At 53724e3 all 1,927 tracked
paths received the conservative withhold disposition, including code outside
the data review. This does not imply that all 1,927 files need permission.
