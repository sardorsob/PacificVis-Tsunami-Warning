"""Static companions to the interactive map. Use only the reviewed public index."""

# ruff: noqa: E501  # HTML templates retain full sentences.
import json
import re
import shutil
import unicodedata
from datetime import datetime
from html import escape
from pathlib import Path

SITE = "https://tsunami-propagation-explorer.vercel.app"
REPO = "https://github.com/sardorsob/Tsunami-Propagation"
NAME = "Tsunami Propagation Explorer"
LINKS = f"""<nav aria-label="Explore the project"><a href="/">Interactive map</a>
<a href="/events/">Event guides</a><a href="/credits.html">Sources</a>
<a href="/mcp/">Local MCP setup</a><a href="{REPO}">GitHub ↗</a></nav>"""
MODES = {
    "bathymetry": "Bathymetry at 6′ · compare ETOPO and GEBCO at equal spacing.",
    "scale": "Resolution · keep ETOPO and change the spacing from 2′ to 6′.",
    "coastal": "Coastal 4′ · compare ETOPO at 2′ and 4′ near the coast.",
    "product": "Grid products · compare ETOPO at 2′ with GEBCO at 6′.",
    "fine": "Fine grids 2′ · compare ETOPO with filtered GEBCO at 2′.",
    "source": "Starting cell · move the start one cell north and compare the estimates.",
    "point": "Point source 2′ · compare ETOPO and filtered GEBCO from one starting cell.",
    "depth": "Switch between ETOPO and GEBCO to compare offshore depths in metres.",
}
POINT_LIMITS = {
    "usp0008rpa": "The model omits the delayed underwater slump. Local timing remains unknown.",
    "official20010623203314130_33": "The model omits the distributed rupture at Atico.",
    "usp000gs2d": "Only the first Manokwari shock sets the clock. Later shocks are excluded.",
    "usp000h2g9": "Only the first Sola shock sets the clock. The stronger later shock is excluded.",
}

MCP = f"""
<h1>Local tsunami MCP server</h1>
<p>Use the Model Context Protocol (MCP) to explore historical tsunami reports with a local
research assistant. The server reads a verified snapshot on your computer over standard
input and output. This website has no hosted MCP endpoint.</p>
<h2>Before you connect</h2>
<p>You need Python 3.12 or 3.13, uv, the
<a href="{REPO}">project checkout</a> and the
<a href="{REPO}/blob/main/docs/data/atlas-dataset.md">verified v1 snapshot</a>.
The public checkout and map files alone cannot supply the research dataset.
Keep the client and model fully local. Do not forward results to hosted services.</p>
<h2>Set up a local client</h2>
<ol><li>From the repository root, run <code>uv sync --locked --inexact --group mcp</code>.</li>
<li>Set the working directory to that root and the command to the absolute path
of <code>.venv/bin/python</code> inside it.</li>
<li>Pass <code>["-m", "scripts.story.atlas_mcp"]</code> as arguments.
The client starts the process and the server verifies the snapshot.</li></ol>
<h2>Follow a report from earthquake to station</h2>
<p>Call <code>describe</code> to check coverage, then
<code>events</code> with <code>{{"query":"Tohoku"}}</code>.
Use the returned event ID with <code>reports</code> and <code>places</code> to locate a report.
Try <code>stations</code> with <code>{{"event_id":"official20110311054624120_30"}}</code>
and use <code>coverage</code> to check a station's available records.</p>
<p>All six queries are read-only. A nearby gauge may differ from the instrument behind
a report. An arrival estimate alone cannot tell you when a warning reached residents.</p>
<p><a href="{REPO}#local-tsunami-mcp-server">Setup and command-line examples on GitHub ↗</a></p>
"""


def metadata(path, title, description):
    return f"""<link rel="canonical" href="{SITE}{path}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:site_name" content="{NAME}">
<meta property="og:type" content="website">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:image" content="{SITE}/atlas-card.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{NAME} · Pacific earthquake locations, 1996–2018">
<meta name="twitter:card" content="summary_large_image">"""


def publish(public: Path, index: Path):
    credits = public / "credits.html"
    original = credits.read_text()
    style = original.split("<style>")[1].split("</style>")[0]
    paths = ["/"]

    def write(path, title, description, body):
        credit = (
            ""
            if path == "/credits.html"
            else "<p>Developed for the PacificVis 2027 Visual Data Storytelling Contest.</p>"
        )
        if path in paths:
            raise ValueError(f"Duplicate page {path}")
        paths.append(path)
        dest = public / path.lstrip("/")
        if path.endswith("/"):
            dest = dest / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} | {NAME}</title>
<meta name="description" content="{escape(description)}">
{metadata(path, title, description)}
<style>{style}
li {{margin-block:.5em}}
code {{color:#ffdf94}}
.open {{display:inline-block;background:#ffbf4b;color:#07162d;padding:12px 16px;
font:bold 1rem monospace;text-decoration:none;border-radius:4px;box-shadow:0 4px #77491b}}
.open:hover {{background:#65f3eb}}
#event-search {{display:block;width:100%;box-sizing:border-box;margin:6px 0;padding:12px;
background:#060e23;border:1px solid #6784ab;color:#fff4d5;font:inherit;border-radius:4px}}
.directory {{padding:0;list-style:none}}
.directory a {{display:block;padding:10px 0;border-bottom:1px solid #6784ab}}
.directory small {{display:block;color:#fff4d5}}
footer {{margin-top:2rem}}
</style></head><body><main>
<nav><a href="/">← All events</a><strong>{NAME}</strong></nav>
{body}
<footer>{LINKS}{credit}</footer>
</main></body></html>""")

    write(
        "/credits.html",
        "Methods and sources",
        "Read how USGS earthquake locations, ETOPO and GEBCO depth grids inform the maps and where the models have limits.",
        original.split("</nav>", 1)[1].split("</main>", 1)[0],
    )
    write(
        "/mcp/",
        "Tsunami data MCP server for local research",
        "Connect a local MCP client to six read-only queries for historical tsunami events, arrival reports, places and station coverage.",
        MCP,
    )
    directory = []
    for event in json.loads(index.read_text())["events"]:
        place = event["label"]
        slug = unicodedata.normalize("NFKD", place).encode("ascii", "ignore").decode()
        slug = re.sub("[^a-z0-9]+", "-", slug.lower()).strip("-")
        utc = datetime.fromisoformat(event["utc"].replace("Z", "+00:00"))
        path = f"/events/{utc:%Y-%m-%d}-{slug}-{utc:%H%M%S}/"
        label = f"{place} · {utc:%d %B %Y}"
        family = event["family"]
        depth = family == "depth"
        kind = {
            "depth": "Offshore depth only",
            "standard": "Tsunami travel times",
            "component": "Single shock travel times",
            "point": "Earthquake point source",
        }[family]
        title = f"{label} · {utc:%H:%M:%S} UTC · {kind}"
        limit = {
            "standard": "Keep the clock fixed and choose Difference to see where the two travel estimates diverge. A smaller gap does not establish accuracy.",
            "depth": "Only shared wet cells have values. The grids may include disconnected waters. Their common vertical datum is unknown. No arrival times or wave animation are available.",
            "component": "The clock starts at this earthquake alone. It excludes other shocks in the sequence.",
            "point": "The calculation starts at a hypothetical earthquake point.",
        }[family]
        if family == "point":
            limit += " " + POINT_LIMITS[event["id"]]
        description = f"{title}. {limit.split('.')[0]}."
        directory.append(
            f'<li><a href="{path}">{escape(label)}<small>{utc:%H:%M:%S} UTC · {kind}</small></a></li>'
        )
        options = "".join(f"<li>{MODES[m]}</li>" for m in event["modes"])
        action = "Compare offshore depths" if depth else "Open travel time map"
        write(
            path,
            title,
            description,
            f"""
<h1>{escape(place)}</h1><p>{utc:%d %B %Y · %H:%M:%S} UTC · {kind}</p>
<p><a class="open" href="/demos.html?view=explore&amp;event={event["id"]}">{action} →</a></p>
<h2>What to look for</h2><p>{limit}</p>
<ul>{options}</ul>
<p>These historical models cannot establish wave height, observed arrival or time to evacuate.</p>
<h2>Earthquake origin</h2>
<p>Latitude {event["lat"]}° · Longitude {event["lon"]}°<br>
<time datetime="{event["utc"]}">{event["utc"]}</time><br>
<a href="https://earthquake.usgs.gov/earthquakes/eventpage/{event["id"]}/">USGS ComCat · {event["id"]} ↗</a></p>
<p><a href="/credits.html">Depth data, calculation methods and limitations</a></p>""",
        )
    shutil.copyfile(Path(__file__).with_name("event-search.js"), public / "event-search.js")
    write(
        "/events/",
        "Pacific earthquakes, 1996–2018",
        "Browse 49 Pacific earthquakes by place and UTC date. Explore travel time models for 46 events and offshore depths for three more.",
        "<h1>Pacific earthquakes, 1996–2018</h1><p>Choose a location to explore its model and sources. All dates use UTC.</p>"
        '<label hidden>Search by place or year<input type="search" id="event-search" placeholder="Try Tohoku or Japan 2011"></label>'
        '<div id="matches" role="status"></div><script defer src="/event-search.js"></script><ul class="directory">'
        + "".join(directory)
        + "</ul>",
    )

    page = public / "demos.html"
    html = page.read_text()
    description = html.split('<meta name="description" content="')[1].split('"')[0]
    schema = {"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "url": SITE + "/"}
    html = html.replace(
        "</head>",
        metadata("/", NAME, description)
        + f'<script type="application/ld+json">{json.dumps(schema)}</script></head>',
    )
    html = html.replace(
        '<div id="root"></div>', f'<div id="root"><h1>{NAME}</h1><p>{description}</p>{LINKS}</div>'
    )
    page.write_text(html)
    (public / "index.html").write_text(html)
    urls = "".join(f"<url><loc>{SITE}{path}</loc></url>\n" for path in paths)
    (public / "sitemap.xml").write_text(
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    )
    (public / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
