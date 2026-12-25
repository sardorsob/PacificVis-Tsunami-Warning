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
NAV = f"""<nav aria-label="Project"><a class="home" href="/">{NAME}</a>
<a href="/events/">Events</a><a href="/methods/">Methods</a><a href="/data/">Data</a><a href="/developers/">Developers</a></nav>"""
LINKS = f"""<nav aria-label="Explore the project"><a href="/">Interactive map</a>
<a href="/events/">Event guides</a><a href="/credits.html">Sources</a>
<a href="https://sardorsob.github.io/Tsunami-Propagation/">Field guide ↗</a><a href="/mcp/">Local MCP setup</a><a href="{REPO}">GitHub ↗</a></nav>"""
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
research assistant. The v2 snapshot covers 106 selected earthquakes from 1996 through October 2026, with 3,594 reports and 347 station entries. It reads a verified snapshot on your computer over standard
input and output. This website has no hosted MCP endpoint.</p>
<h2>Before you connect</h2>
<p>You need Python 3.12 or 3.13, uv, the
<a href="{REPO}">project checkout</a> and the
<a href="{REPO}/blob/main/docs/data/atlas-dataset-v2.md">verified v2 snapshot</a>.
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
<h2>Example MCP call</h2>
<p>After initialization, inspect the tool schemas with <code>tools/list</code>. Pass the following parameters to <code>tools/call</code> on the local client.</p>
<pre><code>{{"name":"events","arguments":{{"query":"Tohoku"}}}}</code></pre>
<p>The local lookup accepts Tōhoku and Tohoku. Use the returned ID to request reports. Keep reported times, published estimates and model clocks separate.</p>
<h2>Find a newer event</h2>
<p>Several earthquakes match Kamchatka in 2025. Include the UTC date to select the 29 July event.</p>
<pre><code>{{"name":"events","arguments":{{"query":"Kamchatka 2025-07-29"}}}}</code></pre>
<pre><code>{{"name":"stations","arguments":{{"event_id":"us6000qw60","offset":60,"limit":10}}}}</code></pre>
<pre><code>{{"name":"coverage","arguments":{{"event_id":"us6000qw60","station_id":"21419"}}}}</code></pre>
<p>These 86 station files have an unresolved time basis. Keep their timestamps separate from UTC. The 57 newer earthquakes follow different selection rules from the original 49.
Only 217 of the 1,683 newer reports include a complete positive duration. Maximum-wave times and arrival components remain separate.</p>
<p>To replay the original 49 events, add <code>--dataset v1</code> to the server command. Use <code>describe</code> to confirm the version.</p>
<p>All six queries are read-only. A nearby gauge may differ from the instrument behind
a report. An arrival estimate alone cannot tell you when a warning reached residents.</p>
<p><a href="{REPO}#local-tsunami-mcp-server">Setup and command-line examples on GitHub ↗</a></p>
<p><a href="https://sardorsob.github.io/Tsunami-Propagation/mcp/">Walk through a station coverage query ↗</a></p>
"""


def metadata(path, title, description, kind="WebPage"):
    schema = {
        "@context": "https://schema.org",
        "@type": kind,
        "name": title,
        "url": SITE + path,
        "description": description,
        "inLanguage": "en",
    }
    if path != "/":
        schema["isPartOf"] = {"@type": "WebSite", "name": NAME, "url": SITE + "/"}
    structured = json.dumps(schema).replace("<", r"\u003c")
    return f"""<script type="application/ld+json">{structured}</script>
<link rel="canonical" href="{SITE}{path}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:site_name" content="{NAME}">
<meta property="og:type" content="website">
<meta property="og:title" content="{escape(title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:image" content="{SITE}/atlas-card.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{NAME} · Pacific earthquake locations, 1996–2026">
<meta name="twitter:card" content="summary_large_image">"""


def publish(public: Path, index: Path):
    credits = public / "credits.html"
    original = credits.read_text()
    scripts = Path(__file__).resolve().parent
    for filename in ("event-search.js", "discovery.css"):
        shutil.copyfile(scripts / filename, public / filename)
    catalog = scripts.parent / "arcade-railway/app/src/demos/catalog.js"
    shutil.copyfile(catalog, public / "catalog.js")
    paths = ["/"]

    def write(path, title, description, body, kind="WebPage"):
        credit = (
            ""
            if path == "/credits.html"
            else "<p>Developed for the PacificVis 2027 Visual Data Storytelling Contest.</p>"
        )
        if path in paths:
            raise ValueError(f"Duplicate page {path}")
        if path == "/404.html":
            tags = '<meta name="robots" content="noindex">'
        else:
            paths.append(path)
            tags = metadata(path, title, description, kind)
        back = '<a class="back" href="/">← All events</a>'
        if path.startswith("/events/"):
            back = "" if path == "/events/" else '<a class="back" href="/events/">← All events</a>'
        dest = public / path.lstrip("/")
        if path.endswith("/"):
            dest = dest / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} | {NAME}</title>
<meta name="description" content="{escape(description)}">
{tags}
<link rel="stylesheet" href="/discovery.css"></head><body class="archive">
{NAV}<main>{back}{body}</main>
<footer>Historical exploration only. Do not use for warnings, navigation or evacuation decisions.
{LINKS}{credit}</footer></body></html>""")

    write(
        "/credits.html",
        "Methods and sources",
        "Read how USGS earthquake locations, ETOPO and GEBCO depth grids inform the maps and where the models have limits.",
        original.split("</nav>", 1)[1].split("</main>", 1)[0],
    )
    write(
        "/mcp/",
        "Tsunami data MCP server for local research",
        "Use six local MCP tools to explore 106 historical earthquakes, 3,594 reports, places and station coverage.",
        MCP,
        "TechArticle",
    )
    write(
        "/methods/",
        "Reading tsunami travel time maps",
        "How to compare modeled travel times, starting cells and offshore depth across Pacific earthquake scenarios.",
        """<h1>How to read the maps</h1>
        <p>Start at the star marking the earthquake. Choose a grid and advance the clock.
        The changing colors show where the model estimates the wave could have travelled in that time.</p>
        <h2>Compare two estimates</h2>
        <p>Keep the clock fixed and switch grids. Select Difference to see where the estimates disagree.
        The comparison can change the depth product, grid spacing or starting cell.
        Check the legend for the pair and subtraction order. A smaller difference cannot establish accuracy.</p>
        <h2>Check what the map can show</h2>
        <p>Blank cells have no estimate. Depth-only maps compare the seafloor and have no travel clock.
        A model time does not measure wave height, an observed arrival or when a warning reached a community.</p>
        <a href="/credits.html">Calculation details, sources and limitations →</a>""",
        "TechArticle",
    )
    write(
        "/data/",
        "Map coverage and data sources",
        "Coverage of 469 public grid comparisons and the difference between modeled travel times and historical reports.",
        """<div class="kicker">Pacific · 1996–2026</div><h1>What the maps cover</h1>
        <p>Explore 106 selected earthquakes. The first 49 come from the historical study. For 2019–2026, we matched 57 Pacific tsunami entries in NOAA’s database to reviewed USGS earthquakes of magnitude 6.5 or greater. Coverage ends with the 24 October 2026 event. Both collections are selective.</p>
        <h2>460 travel-time comparisons</h2>
        <p>91 locations use the standard model, two isolate one shock in a sequence and four start at a hypothetical earthquake point.</p>
        <h2>Nine depth comparisons</h2><p>At nine locations, only offshore depths are available. For six recent earthquakes, the starting cell falls on land or lacks data in at least one grid. We keep the original earthquake location.</p>
        <a class="action" href="/events/">Explore the directory →</a>
        <h2>Sources and reuse</h2>
        <p>USGS ComCat supplies earthquake locations and UTC origins. Depth products come from NOAA ETOPO2v2c and GEBCO 2025.
        See the <a href="/credits.html">methods and credits</a> for versions, processing and limits.</p>
        <p><a href="https://sardorsob.github.io/Tsunami-Propagation/data/">Match event IDs to map files and cite the data ↗</a></p>
        <p>Station traces, reported arrival times, published contours and regional simulations stay in the research edition.
        This site does not offer those files for download.</p>""",
    )
    events = json.loads(index.read_text())["events"]
    example = escape(events[0]["id"])
    write(
        "/developers/",
        "Developer guide",
        "Link to the map by USGS event ID and learn about the separate local research tools.",
        f"""<div class="kicker">Developers</div><h1>Link to an event</h1>
        <p>Choose an event in the <a href="/events/">directory</a> to find its USGS ID. Use Share on the map to copy its default view.
        The link leaves out playback time and comparison settings.</p>
        <pre><code>/demos.html?view=explore&amp;event={example}</code></pre>
        <a href="/demos.html?view=explore&amp;event={example}">Open the {escape(events[0]["label"])} example →</a>
        <h2>Local research tools</h2>
        <p>The site serves static pages and map files. There is no hosted query API or MCP endpoint.</p>
        <a href="/mcp/">Set up the six local MCP queries →</a>""",
        "TechArticle",
    )
    write(
        "/404.html",
        "Page not found",
        "Find another event.",
        '<h1>Event or page unavailable</h1><a href="/events/">Find an event in the directory →</a>',
    )

    def guide_path(event):
        slug = unicodedata.normalize("NFKD", event["label"]).encode("ascii", "ignore").decode()
        slug = re.sub("[^a-z0-9]+", "-", slug.lower()).strip("-")
        utc = datetime.fromisoformat(event["utc"].replace("Z", "+00:00"))
        return f"/events/{utc:%Y-%m-%d}-{slug}-{utc:%H%M%S}/"

    directory = []
    for event in events:
        place = event["label"]
        utc = datetime.fromisoformat(event["utc"].replace("Z", "+00:00"))
        path = guide_path(event)
        related = " · ".join(
            f'<a href="{guide_path(other)}">{other["utc"][:19].replace("T", " ")} UTC</a>'
            for other in events
            if other["id"] != event["id"] and other["label"] == place
        )
        if related:
            related = f"<h2>Other earthquakes near {escape(place)}</h2>{related}"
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
        observation = ""
        if "noaa" in event:
            count = event["reports"]
            unit = "report" if count == 1 else "reports"
            observation = f"""<h2>Historical source</h2>
<p>USGS magnitude {event["magnitude"]:.1f} (Mww). NOAA lists {count} {unit} for this tsunami.
Across the catalog, reports can describe a maximum wave or a field survey. A report count does not tell us how many arrivals were timed.</p>
<p><a href="https://www.ngdc.noaa.gov/hazel/view/hazards/tsunami/event-more-info/{event['noaa']}">NOAA tsunami record {event["noaa"]} ↗</a></p>"""
            if depth:
                limit = "The earthquake falls outside shared water cells on the two starting grids. " + limit
            else:
                limit += " Each clock starts at a single earthquake point. It omits the extent of the rupture and any other shocks."
        description = f"{title}. {limit.split('.')[0]}."
        directory.append(
            f'<li data-id="{event["id"]}" data-family="{family}" data-modes="{" ".join(event["modes"])}">'
            f'<a href="{path}"><strong>{escape(place)}</strong>'
            f'<time datetime="{event["utc"]}">{utc:%Y-%m-%d %H:%M:%S} UTC</time>'
            f'<span>{kind}</span></a></li>'
        )
        options = "".join(f"<li>{MODES[m]}</li>" for m in event["modes"])
        action = "Compare offshore depths" if depth else "Open travel time map"
        write(
            path,
            title,
            description,
            f"""
<h1>{escape(place)}</h1><p>{utc:%d %B %Y · %H:%M:%S} UTC · {kind}</p>
<p><a class="action open" href="/demos.html?view=explore&amp;event={event["id"]}">{action} →</a></p>
<h2>What to look for</h2><p>{limit}</p>
<ul class="comparisons">{options}</ul>
<p>These historical models cannot establish wave height, observed arrival or time to evacuate.</p>
<h2>Earthquake origin</h2>
<p>Latitude {event["lat"]}° · Longitude {event["lon"]}°<br>
<time datetime="{event["utc"]}">{event["utc"]}</time><br>
<a href="https://earthquake.usgs.gov/earthquakes/eventpage/{event["id"]}/">USGS ComCat · {event["id"]} ↗</a></p>{observation}
<p><a href="/credits.html">Depth data, calculation methods and limitations</a></p>{related}""",
        )
    write(
        "/events/",
        "Pacific earthquakes, 1996–2026",
        "Browse 106 Pacific earthquakes by place and UTC date. Explore travel time models for 97 events and offshore depths for nine more.",
        """<div class="kicker">1996–2026 · 106 events</div><h1>Find an event</h1>
        <form role="search" hidden>
        <label>Place, UTC date or event ID<input type="search" id="event-search" name="q" placeholder="Try Japan 2011" maxlength="128"></label>
        <label>Map type<select name="family"><option value="">All</option><option value="travel">All travel times</option></select></label>
        <label>Grid comparison<select name="mode"><option value="">All</option></select></label>
        <button type="reset">Clear</button><p id="matches" role="status"></p></form>
        <ul class="directory">"""
        + "".join(directory)
        + '</ul><script type="module" src="/event-search.js"></script>',
        "CollectionPage",
    )

    page = public / "demos.html"
    html = page.read_text()
    description = html.split('<meta name="description" content="')[1].split('"')[0]
    html = html.replace(
        "</head>",
        metadata("/", NAME, description, "WebSite")
        + '<link rel="stylesheet" href="/discovery.css"></head>',
    )
    html = html.replace(
        '<div id="root"></div>',
        f'<div id="root"><div class="atlas-fallback"><main><h1>{NAME}</h1><p>{description}</p>'
        f'{LINKS}<p>Enable JavaScript for the interactive map.</p></main></div></div>',
    )
    page.write_text(html)
    (public / "index.html").write_text(html)
    urls = "".join(f"<url><loc>{SITE}{path}</loc></url>\n" for path in paths)
    (public / "sitemap.xml").write_text(
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    )
    (public / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
