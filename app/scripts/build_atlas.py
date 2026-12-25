"""Build the public Arcade edition using only files in app/ and the npm toolchain."""

import gzip
import json
import re
import shutil
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

from public_pages import publish

app = Path(__file__).resolve().parents[1]
arcade = app / "arcade-railway"
atlas = app / "atlas"
output = app / "dist-arcade"


def copy_maps(public: Path) -> None:
    manifest = json.loads((atlas / "screened.json").read_text())
    expected = {
        f"{event['id']}.{mode}.bin" for event in manifest["events"] for mode in event["modes"]
    }
    pins = manifest["pins"]
    directory = atlas / "maps"
    if set(pins) != expected or {p.name for p in directory.glob("*.bin")} != expected:
        raise ValueError("Unexpected or missing public map")
    for name in sorted(expected):
        path = directory / name
        if path.is_symlink() or not re.fullmatch(r"[a-z0-9_]+\.[a-z]+\.bin", name):
            raise ValueError("Invalid map path")
        raw = path.read_bytes()
        decoded = gzip.decompress(raw)
        size = 600 * 420 * 5 if name.endswith(".depth.bin") else 860 * 425 * 9
        if len(decoded) != size or sha256(decoded).hexdigest() != pins[name]:
            raise ValueError(f"Map integrity check failed for {name}")
        (public / name).write_bytes(raw)


def build(root: Path) -> None:
    # The edition adapters read original sources and modify a separate copy.
    work = root / "build"
    project = work / "app"
    public = root / "package/public"
    shutil.copytree(app / "src/demos", root / "app/src/demos")
    shutil.copytree(app / "src", project / "src")
    shutil.copytree(arcade / "app", project, dirs_exist_ok=True)
    for name in ("demos.html", "tsconfig.json", "package.json"):
        shutil.copyfile(app / name, project / name)
    shutil.copyfile(atlas / "screened.json", project / "src/demos/screened.json")
    for name in ("adapt.py", "restore.py"):
        shutil.copyfile(arcade / name, work / name)
        subprocess.run([sys.executable, str(work / name), str(root)], check=True)

    demos = project / "src/demos"
    shutil.copyfile(app / "scripts/noaa.ts", demos / "stationData.ts")
    shutil.copyfile(atlas / "gauges.json", demos / "gauges.json")
    shutil.copyfile(atlas / "reportIds.json", demos / "reportIds.json")
    shutil.copyfile(app / "scripts/ReportedTimes.tsx", demos / "story/ArrivalsView.tsx")
    switch = demos / "story/ViewSwitch.tsx"
    switch.write_text(
        switch.read_text().replace(
            '!!entry.records && (["story","paired"] as const).map',
            '(entry.records?(["story","paired","times"] as const):'
            '(["story","times"] as const)).map',
        )
    )
    subprocess.run(["tsc", "-p", "tsconfig.public.json"], cwd=project, check=True)
    subprocess.run(
        ["vite", "build", "--mode", "static", "--config", "vite.public.ts"],
        cwd=project,
        check=True,
    )
    copy_maps(public)
    for name in ("atlas-card.png", "credits.html"):
        shutil.copyfile(arcade / name, public / name)
    publish(public, atlas / "screened.json")
    # Only public/ is published. Keep the research build in dist/samples intact.
    if output.exists():
        shutil.rmtree(output)
    public.rename(output)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix=".atlas-build-", dir=app) as directory:
        build(Path(directory))
