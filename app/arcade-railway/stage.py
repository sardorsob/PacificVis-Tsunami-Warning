import hashlib
import json
import shutil
from pathlib import Path

base = Path(__file__).resolve().parent
pkg = base.parent / "package"
pub = pkg / "public"
shutil.copyfile(base / "server.mjs", pkg / "server.mjs")
shutil.copyfile(base / "credits.html", pub / "credits.html")
manifest = {
    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(pub.iterdir())
    if p.is_file() and not p.is_symlink()
}
assert len(manifest) == 218
(pkg / "checksums.json").write_text(json.dumps(manifest, indent=2) + "\n")
