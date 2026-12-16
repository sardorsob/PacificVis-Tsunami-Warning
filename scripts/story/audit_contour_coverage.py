"""Inventory archived evidence for the app's missing contour layers, offline."""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date, datetime
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
EVENTS = Path("app/demo-public/data/events.json")
MANIFEST = Path("artifacts/provenance/paper-source-manifest-v5.csv")
CATALOG = Path("data/processed/multi-event/foundation-v2/catalog.json")
INVENTORY = "data/raw/ncei/ttt-contours-layer-inventory.json"
INVENTORY_SOURCE = "ncei-ttt-layer-inventory"
INVENTORY_URL = "https://gis.ngdc.noaa.gov/arcgis/rest/services/ttt_contours/MapServer?f=pjson"
APP_EVENT_COUNT = 49
MISSING_LAYER_COUNT = 41
DATE_WINDOW_DAYS = 1
ARCHIVE_FOLDERS = {
    Path("data/raw/ntwc/screen-v1"),
    Path("data/raw/ntwc/batch-2026-10-30"),
}

# Reviewed hrefs on the frozen pages; some captions are outside their anchors.
# These are link observations only, not verified assets or contour products.
LABELLED_MAP_HREFS = {
    "usp000fshy": "/previous.events/11-14-07-Chile/ChileEvent.jpg",
    "usp000g3eq": "/previous.events/04-09-08-Vanuatu/Vanuatu0.jpg",
    "usp000gs2d": "/previous.events/01-03-09-Irian_Jaya/tt.jpg",
    "usp000gsmz": "/previous.events/01-15-09-Kuril_Is/ttvu204177-01.jpg",
    "usp000gv5p": "/previous.events/03-19-09-Tonga/ttvu748666-01.jpg",
    "usp000h2g9": "/previous.events/10-07-09/ttLarge.jpg",
    "usp000h5np": "/previous.events/01-03-10_Solomon/Images/SolomonTT.jpg",
    "usp000hr97": "/previous.events/12-21-10/Images/ttvuldsg4t-02.jpg",
    "usp000hrw0": "/previous.events/12-25-10/Images/ttvuldzjjs-01.jpg",
    "usp000j3mq": "/previous.events/06-24-11_Aleutians/Images/AtkaTT.jpg",
    "usp000j48h": "/previous.events/07-06-11/Images/tt-07-06-11.jpg",
    "usp000j9nm": "/previous.events/10-21-11/Images/ttltfgjf.jpg",
    "usp000jeag": "/previous.events/02-02-12_Vanuatu/Images/tt-02-02-12.jpg",
    "usp000jqvm": "/previous.events/08-27-12/Images/ttvum9ecuc-02.jpg",
    "usp000jr83": "/previous.events/08-31-12/Images/ttvum9me7e-02.jpg",
    "usp000jrsw": "/previous.events/09-05-12/Images/tt-09-05-12.jpg",
    "usp000juhz": "/previous.events/10-28-12/Images/ttvumcl1uw-03.jpg",
    "usc000f40j": "/previous.events/02-08-13/Images/tt-02-08-13.jpg",
    "usc000phx5": "04-12-14_SolomonIs(M7.6)/Images/ttvun4ao39-01.jpg",
    "usc000piqj": "04-13-14_SolomonIs(M7.4)/Images/ttvun3yz0j-01.jpg",
    "usb000sk6k": "10-09-14_SEPacRise(M7.1)/Images/TTTnd5nka-01.jpg",
    "us10006jbi": "09-01-16_NewZealand/Images/ttvuocu3ja-01.jpg",
    "us20007z80": "12-8-16_SolomonIs/Images/ttvuohvnon-02.jpg",
    "us2000cmy3": "1-23-2018_Kodiak/Images/ttvup3054t-03.jpg",
}


class AnchorLinks(HTMLParser):
    """Collect exact, trimmed hyperlink targets from archived HTML."""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Capture hrefs only, excluding standalone images and scripts."""
        if tag == "a":
            self.hrefs.update(value.strip() for name, value in attrs if name == "href" and value)


def snapshot_bytes(
    root: Path,
    path: str,
    manifest_row: dict[str, str],
    url: str,
    digest: str,
) -> bytes:
    """Cross-check the manifest identity and hash the bytes before use."""
    if (path, url, digest) != (
        manifest_row["local_path"],
        manifest_row["url"],
        manifest_row["sha256"],
    ):
        raise ValueError(f"Provenance mismatch: {path}")
    source = root / path
    if source.resolve() != root.resolve() / path:
        raise ValueError(f"Unexpected snapshot path: {path}")
    data = source.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {path}")
    return data


def page_date(key: str) -> str:
    """Parse the NTWC page-key date, independent of the app's UTC date."""
    match = re.match(r"^(\d{1,2})[-_](\d{1,2})[-_](\d{4}|\d{2})(?!\d)", key)
    if match is None:
        raise ValueError(f"No NTWC page-key date: {key}")
    month, day, year = match.groups()
    date_format = "%m-%d-%Y" if len(year) == 4 else "%m-%d-%y"
    return datetime.strptime(f"{month}-{day}-{year}", date_format).date().isoformat()


def audit_contour_coverage(
    source_root: Path,
    events_path: Path,
    manifest_path: Path,
    output: Path,
) -> None:
    """Write one provenance-screened CSV row per null-layer app event."""
    events: list[dict[str, Any]] = json.loads(events_path.read_text(encoding="utf-8"))["events"]
    app_ids = {event["event_id"] for event in events}
    if len(events) != APP_EVENT_COUNT or len(app_ids) != APP_EVENT_COUNT:
        raise ValueError(f"Expected {APP_EVENT_COUNT} unique app IDs")
    targets = [event for event in events if event["layers"] is None]
    if len(targets) != MISSING_LAYER_COUNT:
        raise ValueError(f"Expected {MISSING_LAYER_COUNT} null-layer targets")

    catalog = json.loads((source_root / CATALOG).read_text(encoding="utf-8"))
    entries: list[dict[str, Any]] = catalog["entries"]
    development: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if entry["role"] != "development" or entry["event_id"] not in app_ids:
            continue
        event_id = entry["event_id"]
        if event_id in development:
            raise ValueError(f"Duplicate development identity: {event_id}")
        development[event_id] = entry
    for event in events:
        event_id = event["event_id"]
        if development.get(event_id, {}).get("origin_utc") != event["origin_time_utc"]:
            raise ValueError(f"No exact development identity: {event_id}")

    source_ids: set[str] = {
        development[event["event_id"]]["selection_metadata"]["archive_source_id"]
        for event in targets
    }
    if len(source_ids) != MISSING_LAYER_COUNT:
        raise ValueError("Expected one distinct NTWC archive source per target")
    source_ids.add(INVENTORY_SOURCE)
    manifest: dict[str, dict[str, str]] = {}
    with manifest_path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            source_id = row["source_id"]
            if source_id in source_ids:
                if source_id in manifest:
                    raise ValueError(f"Duplicate manifest source: {source_id}")
                manifest[source_id] = row
    if manifest.keys() != source_ids:
        raise ValueError(f"Missing manifest sources: {sorted(source_ids - manifest.keys())}")

    inventory = json.loads(
        snapshot_bytes(
            source_root,
            INVENTORY,
            manifest[INVENTORY_SOURCE],
            INVENTORY_URL,
            manifest[INVENTORY_SOURCE]["sha256"],
        )
    )
    layer_dates: list[tuple[date, dict[str, int | str]]] = []
    layers: list[dict[str, Any]] = inventory["layers"]
    for layer in sorted(layers, key=lambda layer: layer["id"]):
        layer_date = datetime.strptime(layer["name"].split()[0], "%Y/%m/%d").date()
        layer_dates.append((layer_date, {"id": layer["id"], "name": layer["name"]}))

    rows: list[dict[str, Any]] = []
    archive_paths: set[str] = set()
    for event in sorted(targets, key=lambda event: (event["origin_time_utc"], event["event_id"])):
        event_id = event["event_id"]
        entry = development[event_id]
        selection = entry["selection_metadata"]
        path: str = entry["archive_path"]
        digest: str = entry["archive_sha256"]
        url: str = entry["archive_url"]
        key: str = entry["archive_key"]
        source_id = selection["archive_source_id"]
        if (event_id, path, digest, url, url, key, source_id) != (
            selection["event_id"],
            selection["local_path"],
            selection["source_sha256"],
            selection["archive_url"],
            selection["url"],
            selection["archive_key"],
            selection["source_id"],
        ):
            raise ValueError(f"Archive selection mismatch: {event_id}")
        if Path(path).parent not in ARCHIVE_FOLDERS or Path(path).suffix != ".html":
            raise ValueError(f"Unexpected NTWC archive path: {path}")
        if path in archive_paths:
            raise ValueError(f"Duplicate NTWC archive path: {path}")
        archive_paths.add(path)
        page = urlsplit(url)
        if (page.scheme, page.netloc, page.path, parse_qs(page.query)) != (
            "https",
            "www.tsunami.gov",
            "/previous.events/",
            {"p": [key]},
        ):
            raise ValueError(f"Unexpected NTWC archive URL/key: {event_id}")

        manifest_row = manifest[source_id]
        html = snapshot_bytes(source_root, path, manifest_row, url, digest)
        components = selection["component_event_ids"]
        attribution = selection["attribution_status"]
        sequence = len(components.split(";")) > 1 or attribution == "compound_unresolved"
        href = LABELLED_MAP_HREFS.get(event_id)
        map_url = ""
        link_status = "no_labelled_link_in_screen"
        if href:
            links = AnchorLinks()
            links.feed(html.decode("utf-8", errors="replace"))
            if href not in links.hrefs:
                raise ValueError(f"Reviewed href absent in {event_id}: {href}")
            map_url = urljoin(url, quote(href, safe="/()."))
            link_status = (
                "archived_page_link_sequence_ambiguous" if sequence else "archived_page_link_only"
            )

        origin = event["origin_time_utc"]
        origin_date = date.fromisoformat(origin[:10])
        candidates = [
            layer for day, layer in layer_dates if abs((origin_date - day).days) <= DATE_WINDOW_DAYS
        ]
        rows.append(
            dict(
                event_id=event_id,
                origin_utc=origin,
                label=event["label"],
                latitude=event["latitude"],
                longitude=event["longitude"],
                station_count=event["counts"]["stations"],
                ntwc_reported=event["counts"]["ntwc_reported"],
                ncei_reported=event["counts"]["ncei_reported"],
                ncei_date_screen_status="date_candidate_only"
                if candidates
                else "no_date_candidate",
                ncei_candidate_layers=json.dumps(
                    candidates, ensure_ascii=False, separators=(",", ":")
                ),
                source_page_url=url,
                source_page_date=page_date(key),
                archive_path=path,
                archive_sha256=digest,
                source_id=source_id,
                source_key=key,
                source_accessed_on=manifest_row["accessed_on"],
                source_terms=manifest_row["license_or_terms"],
                component_event_ids=components,
                component_scope=attribution,
                static_map_url=map_url,
                static_map_link_status=link_status,
            )
        )

    with output.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run the frozen app-index audit with explicitly located local sources."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", default=ROOT, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    audit_contour_coverage(args.source_root, ROOT / EVENTS, ROOT / MANIFEST, args.output)
    print(
        f"Audited {MISSING_LAYER_COUNT}/{APP_EVENT_COUNT} events with null layers → {args.output}"
    )


if __name__ == "__main__":
    main()
