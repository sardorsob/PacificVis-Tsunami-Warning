import collections
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

assert __debug__
root = Path(sys.argv[1]).resolve()
out = Path(__file__).resolve().parent.parent
audit = out / "audit"
data = root / "app/dist/samples/data"
private = out / "local-only"
private.mkdir(exist_ok=True)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def checked(p, h):
    assert not p.is_symlink() and p.is_file()
    b = p.read_bytes()
    assert sha(b) == h, p.name
    return b


def write(name, b):
    (private / name).write_bytes(b)
    return dict(file=name, bytes=len(b), sha256=sha(b))


def encode(x):
    return json.dumps(x, separators=(",", ":"), allow_nan=False).encode()


ledger = {
    r["source_id"]: r
    for n in ["source", "paper-source"]
    for r in csv.DictReader(open(root / f"artifacts/provenance/{n}-manifest.csv"))
}
agency, notice = [
    {s["id"]: s for s in json.load(open(audit / f))["stations"]}
    for f in ["stations.json", "notices.json"]
]
events = {e["event_id"]: e for e in json.load(open(data / "events.json"))["events"] if e["records"]}
review = json.load(open(root / "data/interim/regional-qc-v1/review.json"))

names = dict(
    re.findall(r'\["(\d+)", "([^"]+)"\]', (root / "app/src/demos/placeNames.ts").read_text())
)
records = []
sets = {}
for eid, e in sorted(events.items()):
    ref = e["records"]
    d = data / ref["bundle_id"]
    m = json.loads(checked(d / "manifest.json", ref["manifest_sha256"]))
    assert (
        m["event"]["event_id"] == eid
        and "public_story_scene_promotion" in m["release"]["prohibited_uses"]
    )
    first = m["schema_version"] == "1"
    assets = {a["path"]: a for a in m["assets"]}
    geo = json.loads(checked(d / "geometry.json", assets["geometry.json"]["sha256"]))
    files = {}
    keep = []
    for s in m["stations"]:
        sid = s["station_id"]
        src = s["source"]
        key = src["source_id"]
        if not key.startswith("coops-"):
            continue
        receipt = ledger[key]
        url = urlparse(receipt["url"])
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        product = s.get("product", "one_minute_water_level")
        interval = 1 if product == "one_minute_water_level" else 6
        assert (
            url.hostname == "api.tidesandcurrents.noaa.gov"
            and receipt["accessed_on"]
            and receipt["sha256"] == src["sha256"]
        )
        assert (
            q["station"] == sid
            and q["product"] == product
            and q["time_zone"] == "gmt"
            and q["units"] == "metric"
            and q["datum"] == s.get("vertical_datum", s.get("vertical_reference"))
            and s["units"] == "m"
        )
        p = root / receipt["local_path"]
        assert p.resolve().is_relative_to((root / "data/raw").resolve())
        raw = json.loads(checked(p, receipt["sha256"]))
        assert raw["metadata"]["id"] == sid
        if interval == 6:
            assert all(r.get("q") == "v" for r in raw["data"])
        rel = "stations/" + sid + (".json" if first else ".csv.gz")
        b = checked(d / rel, assets[rel]["sha256"])
        assert len(b) == assets[rel]["bytes"]
        if not first:
            assert review["station_sources"]["data/" + d.name + "/" + rel] == [key]
        if first:
            rows = json.loads(b)["rows"]
            assert len(rows) == s["observation_count"] and all(
                r[1] == key and r[2] == sid and r[8] == "m" and r[9] == q["datum"] for r in rows
            )
            series = [(r[4], r[5], r[13]) for r in rows]
        else:
            rows = list(csv.DictReader(io.StringIO(gzip.decompress(b).decode())))
            assert len(rows) == s["rows"] and all(
                r["source_id"] == key
                and r["event_id"] == eid
                and r["station_key"] == "coops-" + sid
                and r["units"] == "m"
                and r["vertical_datum"] == q["datum"]
                for r in rows
            )
            series = [
                (
                    r["timestamp_utc"],
                    float(r["numeric_value"]) if r["value_state"] != "blank" else None,
                    json.loads(r["qc_json"]),
                )
                for r in rows
            ]
        expected = []
        for r in raw["data"]:
            t = r["t"].replace(" ", "T") + ":00Z"
            if not first and not m["window"]["start_utc"] <= t < m["window"]["end_utc_exclusive"]:
                continue
            expected.append(
                (
                    t,
                    float(r["v"]) if r["v"] else None,
                    {k: v for k, v in r.items() if k not in ("t", "v")},
                )
            )
        if series != expected:
            print(
                key,
                len(series),
                len(expected),
                next(((a, b2) for a, b2 in zip(series, expected, strict=False) if a != b2), None),
            )
            raise ValueError("row mismatch")
        times = [dt.datetime.fromisoformat(t.replace("Z", "+00:00")) for t, v, c in series]
        assert all(a < b2 for a, b2 in zip(times, times[1:], strict=False)) and all(
            v is None or math.isfinite(v) for t, v, c in series
        )
        meta = agency[sid]
        assert not notice[sid]["disclaimers"]["disclaimers"]
        records.append(
            dict(
                event=eid,
                station=sid,
                name=s["name"],
                product=product,
                minutes=interval,
                quality="preliminary" if interval == 1 else "verified",
                datum=q["datum"],
                units="m",
                timezone="UTC",
                rows=len(rows),
                blank=sum(v is None for t, v, c in series),
                gaps=sum(
                    (t2 - t1).total_seconds() > 60 * interval
                    for t1, t2 in zip(times, times[1:], strict=False)
                ),
                start=series[0][0],
                last=series[-1][0],
                affiliation_now=meta["affiliations"],
                established=meta["details"]["established"],
                current_position_change_deg=round(
                    max(
                        abs(meta["lat"] - s["latitude"]),
                        abs((meta["lng"] - s["longitude"] + 180) % 360 - 180),
                    ),
                    6,
                ),
                publisher=receipt["publisher"],
                source=key,
                url=receipt["url"],
                retrieved=receipt["accessed_on"],
                terms=receipt["license_or_terms"],
                source_sha=receipt["sha256"],
                asset_sha=sha(b),
                preview="pass",
                public="hold",
                reason="Historical contributor unconfirmed; descriptive-only project release",
            )
        )
        files[sid] = write(eid + "-" + sid + ".trace", b)
        if names[sid] != s["name"]:
            s["source_name"], s["name"] = s["name"], names[sid]
        keep.append(s)
    assert len(files) == len(keep) >= 2
    m["stations"] = keep
    m["input_fingerprints"] = []
    m["assets"] = [a for a in m["assets"] if a["path"].split("/")[-1].split(".")[0] in files]
    m["accounting"] = dict(
        station_count=len(keep), rows=sum(s.get("rows", s.get("observation_count")) for s in keep)
    )
    if first:
        m["default_state"]["pinnedStationId"] = "9419750"
    elif m["default_station_id"] not in files:
        m["default_station_id"] = keep[0]["station_id"]
    points = [p for p in geo["points"] if p["id"] in files]
    assert {p["id"] for p in points} == set(files)
    sets[eid] = dict(manifest=m, points=points, files=files)
assert len(records) == 233 and len(sets) == 14 and len({r["station"] for r in records}) == 51
with open(audit / "records.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
print(write("stations.index", encode(sets)))
print(
    len(records),
    sum(r["rows"] for r in records),
    collections.Counter(r["quality"] for r in records),
    sum(r["blank"] for r in records),
    sum(r["gaps"] for r in records),
)
