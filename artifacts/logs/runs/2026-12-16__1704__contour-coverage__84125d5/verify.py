"""Offline recheck; run from the audit checkout with Pillow installed."""

import csv
from hashlib import sha256
from pathlib import Path

from PIL import Image

run = Path(__file__).parent
out = Path("artifacts/eda/story/contour-coverage") / run.name
with (out / "coverage.csv").open() as f:
    rows = {r["event_id"]: r for r in csv.DictReader(f) if r["static_map_url"]}
with (run / "http.csv").open() as f:
    http = list(csv.DictReader(f))
assert len(rows) == len(http) == 24
results = []
for item in http:
    event = item["event_id"]
    ref = rows.pop(event)
    path = Path("data/raw/ntwc/contour-audit-v1") / (event + ".jpg")
    b = path.read_bytes()
    assert (item["url"], item["response"], item["mime"]) == (
        ref["static_map_url"],
        "200",
        "image/jpeg",
    )
    assert len(b) == int(item["bytes"]) and b.endswith(b"\xff\xd9")
    assert sha256(b[:64]).hexdigest() == item["probe_sha256_64"]
    with Image.open(path) as im:
        im.load()
        assert im.format == "JPEG"
        results.append(
            dict(
                **item,
                local_path=str(path),
                sha256=sha256(b).hexdigest(),
                width=im.width,
                height=im.height,
                exif_gps_tag=34853 in im.getexif(),
                accessed_on="2026-12-16",
                publisher="NOAA/NWS NTWC archive",
                reuse="unreviewed; internal research only",
                sequence_scope=ref["component_scope"],
                status="decoded JPEG; not vector data or event verification",
            )
        )
assert not rows
with (out / "static-map-receipts.csv").open(newline="") as f:
    expected = list(csv.DictReader(f))
if expected != [{k: str(v) for k, v in item.items()} for item in results]:
    raise ValueError("Archived map does not match the original full-file receipt")
print(
    len(results),
    len(set(x["sha256"] for x in results)),
    sum(int(x["bytes"]) for x in results),
    set((x["width"], x["height"], x["exif_gps_tag"]) for x in results),
)
