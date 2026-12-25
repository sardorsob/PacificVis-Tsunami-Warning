"""Build the public Arcade edition using only files in app/ and the npm toolchain."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from public_pages import publish

app = Path(__file__).resolve().parents[1]
arcade = app / "arcade-railway"
atlas = app / "atlas"
output = app / "dist-arcade"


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

    subprocess.run(["tsc", "-p", "tsconfig.public.json"], cwd=project, check=True)
    subprocess.run(
        ["vite", "build", "--mode", "static", "--config", "vite.public.ts"],
        cwd=project,
        check=True,
    )
    for path in (atlas / "maps").glob("*.bin"):
        shutil.copyfile(path, public / path.name)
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
