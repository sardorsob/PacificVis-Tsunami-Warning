"""Copy only pinned reviewed fields into a fresh build stage."""

import gzip
import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
zipname = root / "artifacts/generated/pacific-atlas-railway.zip"


def digest(b):
    return sha256(b).hexdigest()


def check(ok):
    if not ok:
        raise ValueError("Unexpected asset or integrity mismatch")


check(
    digest(zipname.read_bytes())
    == "9e74727a9bac2dff82212307fdab9d8a9299bbe473afe4f47bbea3d26e46ad7d"
)
for name, h in {
    "land-50m.svgpath": "4a95a1198c4f4296416d6780311311558ca6c6d0096fb14064271ceafae22f50",
    "land-110m.svgpath": "79ef8b74db6bb094104ec68720fa4b71fb0a852876699e37058ef1bc3fa50cbb",
    "borders-50m.svgpath": "7e82b5725f020c454288dd7553d408aa7828e14ed119768b87627c641c301d70",
    "relief.webp": "0a2ca331cb9ccc9acf5ac6280c8d8aebb452814658e42437cd1a4d5ee0b1f46e",
}.items():
    check(digest((here / "app/src/demos/story" / name).read_bytes()) == h)
out = here.parent / "package"
data = out / "public"
data.mkdir(parents=True, exist_ok=False)
legacy = json.loads((root / "artifacts/eda/story/grid-sensitivity-v1/index.json").read_text())[
    "cohort"
]
pins = {}
(out / "Dockerfile").write_bytes((here / "Dockerfile").read_bytes())
with ZipFile(zipname) as z:
    for f in [".dockerignore", "railway.toml"]:
        (out / f).write_bytes(z.read(f))
    manifest = json.loads(z.read("checksums.json"))
    check(
        digest(z.read("checksums.json"))
        == "c7bff0cd0459f2f1d57e798bac92abc4214b8413b76bf27ef04491973b66d8d7"
    )
    events = sorted(json.loads(z.read("public/events.json")), key=lambda e: e["utc"])
    for e in events:
        e["legacy"] = e["id"] in legacy
        for mode in e["modes"]:
            file = f"{e['id']}.{mode}.bin"
            check(
                re.fullmatch(
                    r"[a-z0-9_]+\.(fine|product|scale|point|source|bathymetry|depth|coastal)\.bin",
                    file,
                )
            )
            buf = z.read("public/" + file)
            check(digest(buf) == manifest[file])
            raw = gzip.decompress(buf)
            check(len(raw) == (600 * 420 * 5 if mode == "depth" else 860 * 425 * 9))
            pins[file] = digest(raw)
            (data / file).write_bytes(buf)
check(len(events) == 49 and len(pins) == 211 and sum(e["legacy"] for e in events) == 8)
(here / "app/src/demos/screened.json").write_text(
    json.dumps(dict(events=events, pins=pins), ensure_ascii=False)
)
print(len(events), len(pins))
