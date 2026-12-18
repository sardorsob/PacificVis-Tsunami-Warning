"""Join the 41 gap IDs to catalog source metadata and reviewed public leads. No fit or export."""

import collections
import csv
import hashlib
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
out = Path("artifacts/eda/story/contour-coverage") / Path(__file__).parent.name
# Manual NCTR directory screen; geography and date leads, not accepted crosswalks.
leads = {
    "official20030925195006360_27": "https://nctr.pmel.noaa.gov/hokkaido20030925.html",
    "official20010623203314130_33": "https://nctr.pmel.noaa.gov/peru_pmel.html",
    "usp0008rpa": "https://nctr.pmel.noaa.gov/PNG/png_pmel.html",
    "usp0007jcu": "https://nctr.pmel.noaa.gov/andreanov960610.html",
    "usp000juhz": "https://nctr.pmel.noaa.gov/queencharlotte20121027/",
    "us20007z80": "https://nctr.pmel.noaa.gov/solomon20161208/",
    "us2000cmy3": "https://nctr.pmel.noaa.gov/alaska20180123/",
    "us10006jbi": "https://nctr.pmel.noaa.gov/newzealand20160901/",
    "usc000piqj": "https://nctr.pmel.noaa.gov/solomon20140413/index.html",
    "usc000phx5": "https://nctr.pmel.noaa.gov/solomon20140412/index.html",
    "usp000jrsw": "https://nctr.pmel.noaa.gov/costarica20120905/",
    "usp000jqvm": "https://nctr.pmel.noaa.gov/elsalvador20120826/",
    "usp000j48h": "https://nctr.pmel.noaa.gov/kermadec20110706/",
    "usp000hr97": "https://nctr.pmel.noaa.gov/bonin20101221/",
    "usp000h5np": "https://nctr.pmel.noaa.gov/solomon20100103/",
    "usp000h2g9": "https://nctr.pmel.noaa.gov/vanuatu20091007/",
    "usp000fshy": "https://nctr.pmel.noaa.gov/chile20071114.html",
    "usp0009j4n": "https://nctr.pmel.noaa.gov/database_devel.html",
}
# macOS Vision text extraction, not corrected; month/day is ambiguous for East Pacific Rise.
ocr = {
    "us10006jbi": "9/1/2016 16:37:57",
    "us20007z80": "12/8/2016 17:38:48",
    "us2000cmy3": "1/23/2018 09:31:41",
    "usb000sk6k": "9/10/2014 02:14:32",
    "usc000f40j": "2/8/2013 15:26:43",
    "usc000phx5": "4/12/2014 20:14:40",
    "usc000piqj": "4/13/2014 12:36:19",
    "usp000j3mq": "6/24/2011 03:09:40",
    "usp000j48h": "7/6/2011 19:03:16",
    "usp000j9nm": "10/21/2011 17:57:16",
    "usp000jeag": "2/2/2012 13:34:43",
    "usp000jqvm": "8/27/2012 04:37:24",
    "usp000jr83": "8/31/2012 12:47:36",
    "usp000jrsw": "9/5/2012 14:42:12",
    "usp000juhz": "10/28/2012 03:04:10",
}

with (out / "coverage.csv").open() as f:
    gaps = list(csv.DictReader(f))
ids = {row["event_id"] for row in gaps}
catalog = json.loads((root / "data/processed/multi-event/foundation-v2/catalog.json").read_bytes())
entries = {
    e["event_id"]: e
    for e in catalog["entries"]
    if e["role"] == "development" and e["event_id"] in ids
}
src = {s: eid for eid, e in entries.items() for s in e["waveform_source_ids"]}
assert len(src) == sum(e["waveform_sources"] for e in entries.values()) == 542
with Path("artifacts/provenance/paper-source-manifest-v5.csv").open() as f:
    records = [r for r in csv.DictReader(f) if r["source_id"] in src]
assert len(records) == len(src) and {r["source_id"] for r in records} == src.keys()
checked = collections.Counter()
for row in records:
    sid = row["source_id"]
    if row["local_path"] == "not-downloaded":
        assert sid == "ia-window-0fa1a8c9351f76a0194e" and row["status"] == "blocked"
        continue
    p = (root / row["local_path"]).resolve()
    assert p.is_relative_to((root / "data/raw").resolve())
    assert hashlib.sha256(p.read_bytes()).hexdigest() == row["sha256"]
    checked[src[sid]] += 1
m = json.loads((root / "data/processed/arrival-waveforms/foundation-v5/manifest.json").read_bytes())
sources = [
    s for s in m["sources"] if s["source_id"] in src and s["event_id"] == src[s["source_id"]]
]
assert len(sources) == len(src) and {s["source_id"] for s in sources} == src.keys()
result = []
for row in gaps:
    eid = row["event_id"]
    e = entries[eid]
    counts = collections.Counter(s["processing_status"] for s in sources if s["event_id"] == eid)
    series = [
        s for s in m["series_coverage"] if s["event_id"] == eid and s["purpose"] == "event_window"
    ]
    accepted = {s["display_station_key"] for s in series if s["display_eligible"]}
    assert len(accepted) == e["display_usable_station_count"]
    other = sorted(
        {
            s["provider"] + ":" + s["station_key"]
            for s in series
            if not s["display_eligible"]
            and s["coverage_fraction"] >= 0.8
            and s["longest_supported_minutes"] >= 60
        }
    )
    action = "screen other archives"
    if row["static_map_url"]:
        action = "seek native lines and verify source"
    if other and not int(row["station_count"]):
        action = "review provider identity and units; preserve eligibility rules"
    if eid == "usp000gsmz":
        action = "review Wake product offset and identity"
    if eid == "usb000sk6k":
        action = "hold: printed date order unresolved"
    if row["component_scope"] == "compound_unresolved":
        action = "hold: resolve sequence attribution"
    result.append(
        dict(
            event_id=eid,
            origin_utc=row["origin_utc"],
            label=row["label"],
            app_stations=row["station_count"],
            ntwc_jpeg=bool(row["static_map_url"]),
            map_ocr_unverified=ocr.get(eid, ""),
            nctr_lead_only=leads.get(eid, ""),
            prior_source_ids=sum(counts.values()),
            local_sha_matches=checked[eid],
            normalized_sources=counts["normalized_source_samples"],
            header_evidence=counts["verified_header_evidence"],
            unparsed=counts["retained_unparsed_source"],
            provider_unavailable=counts["unavailable_provider_response"],
            missing_download=counts["unavailable"],
            display_eligible_sites=len(accepted),
            other_series_codes_not_verified_sites=";".join(other),
            suggested_check=action,
        )
    )
assert ids >= leads.keys() and ids >= ocr.keys()
with (out / "recovery.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(result[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(result)
print(
    collections.Counter(s["processing_status"] for s in sources), sum(checked.values()), len(leads)
)
print(
    [
        (r["event_id"], r["other_series_codes_not_verified_sites"])
        for r in result
        if r["app_stations"] == "0" and r["other_series_codes_not_verified_sites"]
    ]
)
