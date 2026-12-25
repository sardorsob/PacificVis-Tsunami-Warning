import hashlib
import json
import shutil
from pathlib import Path

base = Path(__file__).resolve().parent
pkg = base.parent / "package"
pub = pkg / "public"
shutil.copyfile(base / "server.mjs", pkg / "server.mjs")
shutil.copyfile(base / "credits.html", pub / "credits.html")
shutil.copyfile(base / "atlas-card.png", pub / "atlas-card.png")
page = pub / "demos.html"
markup = page.read_text()
assert markup.count("</head>") == 1
card = """<meta property="og:type" content="website"/>
<meta property="og:title" content="Tsunami Propagation Explorer"/>
<meta property="og:description" content="Explore 49 historical earthquakes across the Pacific."/>
<meta property="og:image" content="/atlas-card.png"/>
<meta property="og:image:width" content="1200"/>
<meta property="og:image:height" content="630"/>
<meta property="og:image:alt" content="Tsunami Propagation Explorer, with historical earthquake locations across the Pacific."/>
<meta name="twitter:card" content="summary_large_image"/>
"""
page.write_text(markup.replace("</head>", card + "</head>"))
manifest = {
    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(pub.iterdir())
    if p.is_file() and not p.is_symlink()
}
assert len(manifest) == 219
(pkg / "checksums.json").write_text(json.dumps(manifest, indent=2) + "\n")
