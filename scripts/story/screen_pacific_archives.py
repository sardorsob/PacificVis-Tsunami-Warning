"""Screen frozen coverage gaps against local, receipt-bound NOAA archive indexes."""

from __future__ import annotations

import argparse
import csv
import json
import re
from calendar import month_name
from dataclasses import asdict, dataclass
from datetime import date, datetime
from hashlib import sha256
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path("artifacts/eda/story/contour-coverage/2026-12-16__1704__contour-coverage__84125d5")
CACHE = Path("data/raw/pacific-coverage-v1")
BUNDLE = Path("artifacts/eda/story/pacific-coverage-v1")
DATE_WINDOW_DAYS = 1
MONTHS = {
    key: i
    for i, name in enumerate(month_name)
    if i
    for key in (name.casefold(), name[:3].casefold())
}
MONTHS["sept"] = 9
MONTH_PATTERN = "|".join(sorted(MONTHS, key=len, reverse=True))
ISO = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_/]?(\d{2})[-_/]?(\d{2})(?!\d)")
YMD = re.compile(r"(?<!\d)((?:19|20)\d{2})[-_/](\d{1,2})[-_/](\d{1,2})(?!\d)")
MDY = re.compile(r"(?<!\d)(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})(?!\d)")
MONTH_DAY = re.compile(
    rf"\b({MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?[,]?\s+((?:19|20)\d{{2}})\b",
    re.I,
)
DAY_MONTH = re.compile(
    rf"\b(\d{{1,2}})\s+({MONTH_PATTERN})\.?[,]?\s+((?:19|20)\d{{2}})\b",
    re.I,
)
YEAR_MONTH_DAY = re.compile(
    rf"\b((?:19|20)\d{{2}})\s+({MONTH_PATTERN})\.?\s+(\d{{1,2}})\b",
    re.I,
)
PMEL_ROWS = re.compile(r"^\s*events\[(\d+)\]\s*=\s*(\[.*\]);", re.M)
NCEI_ROWS = re.compile(
    r'<button\b[^>]*data-target="(#collapse-\d+)"[^>]*>\s*'
    r'<div class="accordion-icon-text-wrapper">(.*?)</div>',
    re.S,
)
COMPACT_HREF = re.compile(r"(?<=[a-z])(\d{2})(\d{2})(\d{2})(?=\.|/|$)", re.I)
TIMING = re.compile(r"travel[\s_-]*time|arrival[\s_-]*time|arrival[\s_-]*contour|\bttt", re.I)
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".svg", ".gif", ".webp", ".pdf"}
NATIVE_EXT = {".nc", ".grd", ".xyz", ".tif", ".tiff", ".json", ".geojson", ".kml", ".kmz", ".shp"}


@dataclass(frozen=True)
class Link:
    url: str
    label: str


@dataclass(frozen=True)
class DateHit:
    day: date
    url: str
    label: str
    basis: str


@dataclass(frozen=True)
class Lead:
    kind: str
    url: str
    label: str


@dataclass(frozen=True)
class Snapshot:
    key: str
    url: str = ""
    http_status: str = ""
    sha256: str = ""
    checked_utc: str = ""
    document: str | None = None


class ArchiveParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[Link] = []
        self.blocks: list[str] = []
        self.block: list[str] = []
        self.href = ""
        self.link_label: list[str] = []
        self.ignore = False

    def flush(self) -> None:
        text = " ".join(" ".join(self.block).split())
        if text:
            self.blocks.append(text)
        self.block.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self.ignore = True
        if self.ignore:
            return
        attributes = dict(attrs)
        if tag == "a":
            href = attributes.get("href") or ""
            url = urljoin(self.base_url, href)
            if (
                href
                and not href.startswith("#")
                and urlsplit(url).scheme in {"http", "https", "ftp"}
            ):
                self.href = url
                self.link_label.clear()
        if tag == "img" and self.href and attributes.get("alt"):
            self.link_label.append(attributes["alt"] or "")
        if tag in {"br", "tr", "li", "p", "h1", "h2", "h3", "h4", "hr"}:
            self.flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.ignore = False
        if self.ignore:
            return
        if tag == "a" and self.href:
            self.links.append(Link(self.href, " ".join(" ".join(self.link_label).split())))
            self.href = ""
            self.link_label.clear()
        if tag in {"tr", "li", "p", "h1", "h2", "h3", "h4", "div"}:
            self.flush()

    def handle_data(self, data: str) -> None:
        if not self.ignore:
            self.block.append(data)
            if self.href:
                self.link_label.append(data)


def parse(document: str, base_url: str) -> ArchiveParser:
    parser = ArchiveParser(base_url)
    parser.feed(document)
    parser.close()
    parser.flush()
    return parser


def dates_in(text: str, *, href: bool = False) -> set[date]:
    result: set[date] = set()

    def add(year: int, month: int, day: int) -> None:
        try:
            result.add(date(year, month, day))
        except ValueError:
            return

    for pattern in (ISO, YMD):
        for year, month, day in pattern.findall(text):
            add(int(year), int(month), int(day))
    for month, day, year in MDY.findall(text):
        add(int(year), int(month), int(day))
        if int(month) <= 12 and int(day) <= 12:
            # Absent a documented input convention, keep the possible day-first date too.
            add(int(year), int(day), int(month))
    for month, day, year in MONTH_DAY.findall(text):
        add(int(year), MONTHS[month.casefold()], int(day))
    for day, month, year in DAY_MONTH.findall(text):
        add(int(year), MONTHS[month.casefold()], int(day))
    for year, month, day in YEAR_MONTH_DAY.findall(text):
        add(int(year), MONTHS[month.casefold()], int(day))
    if href:
        for year, month, day in COMPACT_HREF.findall(text):
            numeric = int(year)
            add(1900 + numeric if numeric >= 70 else 2000 + numeric, int(month), int(day))
    return result


def index_entries(document: str, base_url: str) -> list[DateHit]:
    parsed = parse(document, base_url)
    entries = {
        DateHit(day, link.url, link.label, basis)
        for link in parsed.links
        for basis, days in (
            ("static_anchor_date", dates_in(link.label)),
            ("static_href_date_token", dates_in(unquote(urlsplit(link.url).path), href=True)),
        )
        for day in days
    }
    linked = {entry.day for entry in entries}
    entries.update(
        DateHit(day, "", block, "static_surrounding_text_date")
        for block in parsed.blocks
        for day in dates_in(block)
        if day not in linked
    )
    return sorted(entries, key=lambda row: (row.day, row.url, row.label, row.basis))


def index_hits(document: str, base_url: str, target_day: date) -> list[DateHit]:
    return [
        hit
        for hit in index_entries(document, base_url)
        if abs((hit.day - target_day).days) <= DATE_WINDOW_DAYS
    ]


def pmel_index_entries(document: str, base_url: str) -> list[DateHit]:
    """Parse declared event dates from static JS array literals without running JavaScript."""
    entries: list[DateHit] = []
    for index, raw in PMEL_ROWS.findall(document):
        _, _, date_label, name, _, primary, extra, _ = json.loads(raw)
        if date_label == "Simulated":
            continue
        days = dates_in(date_label)
        if len(days) != 1:
            raise ValueError(f"Unexpected PMEL events[{index}] date: {date_label}")
        day = next(iter(days))
        for link in parse(f"{primary} {extra}", base_url).links or [Link("", "")]:
            entries.append(
                DateHit(day, link.url, f"{name} | {date_label} | {link.label}", "pmel_event_array")
            )
    return entries


def ncei_index_entries(document: str, base_url: str) -> list[DateHit]:
    entries: list[DateHit] = []
    for fragment, inner in NCEI_ROWS.findall(document):
        header = unescape(re.sub(r"<[^>]+>", " ", inner))
        days = dates_in(header)
        if len(days) != 1:
            raise ValueError(f"Unexpected NCEI significant-events heading: {header}")
        entries.append(DateHit(next(iter(days)), base_url + fragment, header, "ncei_event_heading"))
    return entries


def direct_leads(document: str, base_url: str) -> list[Lead]:
    leads: list[Lead] = []
    seen: set[str] = set()
    for link in parse(document, base_url).links:
        path = unquote(urlsplit(link.url).path)
        ext = Path(path).suffix.lower()
        timing_hint = TIMING.search(f"{link.label} {path}") is not None
        if link.url in seen or not (timing_hint or ext in NATIVE_EXT):
            continue
        seen.add(link.url)
        kind = (
            "rendered_image_lead"
            if ext in IMAGE_EXT
            else "possible_native_file_lead"
            if ext in NATIVE_EXT and timing_hint
            else "native_extension_semantics_unverified"
            if ext in NATIVE_EXT
            else "time_product_page_or_other_lead"
        )
        leads.append(Lead(kind, link.url, link.label))
    return leads


def read_rows(path: Path, key: str) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_key = {row[key]: row for row in rows}
    if len(by_key) != len(rows):
        raise ValueError(f"Duplicate {key} in {path}")
    return by_key


def snapshot(key: str, receipts: dict[str, dict[str, str]], cache_root: Path) -> Snapshot:
    receipt = receipts.get(key)
    if receipt is None:
        return Snapshot(key)
    status, digest = receipt["http_status"], receipt["sha256"]
    text = None
    if status == "200":
        payload = (cache_root / f"{key}.html").read_bytes()
        if sha256(payload).hexdigest() != digest:
            raise ValueError(f"Archive SHA-256 mismatch: {key}")
        text = payload.decode("utf-8", errors="replace")
    return Snapshot(key, receipt["url"], status, digest, receipt["checked_utc"], text)


def receipt_fields(snap: Snapshot, prefix: str) -> dict[str, str]:
    return {
        f"{prefix}_url": snap.url,
        f"{prefix}_http_status": snap.http_status,
        f"{prefix}_checked_utc": snap.checked_utc,
        f"{prefix}_sha256": snap.sha256,
        f"{prefix}_cache_path": str(CACHE / f"{snap.key}.html")
        if snap.document is not None
        else "",
    }


def index_screen(snap: Snapshot, entries: list[DateHit], day: date, prefix: str) -> dict[str, str]:
    hits = [e for e in entries if abs((e.day - day).days) <= DATE_WINDOW_DAYS]
    status = (
        "unavailable"
        if snap.document is None
        else "unrecognized_date_index"
        if not entries
        else "same_day_date_lead_only"
        if any(h.day == day for h in hits)
        else "adjacent_day_near_lead_only"
        if hits
        else "no_date_hit_in_snapshot"
    )
    return {
        f"{prefix}_status": status,
        f"{prefix}_dates": ";".join(sorted({h.day.isoformat() for h in hits})),
        f"{prefix}_hrefs": json.dumps(sorted({h.url for h in hits if h.url})),
        f"{prefix}_evidence": json.dumps(
            [
                {
                    **asdict(h),
                    "day": h.day.isoformat(),
                    "days_from_origin": (h.day - day).days,
                    "href_date_tokens": sorted(
                        d.isoformat() for d in dates_in(unquote(urlsplit(h.url).path), href=True)
                    ),
                }
                for h in hits
            ],
            ensure_ascii=True,
        ),
        **receipt_fields(snap, prefix),
    }


def audit(source_root: Path, repo_root: Path) -> list[dict[str, str]]:
    coverage_path, recovery_path = (
        repo_root / BASELINE / f"{n}.csv" for n in ("coverage", "recovery")
    )
    coverage, recovery = read_rows(coverage_path, "event_id"), read_rows(recovery_path, "event_id")
    if len(coverage) != 41 or coverage.keys() != recovery.keys():
        raise ValueError("Expected the same 41 frozen coverage and recovery event IDs")
    if sum(bool(row["nctr_lead_only"]) for row in recovery.values()) != 18:
        raise ValueError("Expected 18 prior PMEL direct leads")
    receipts_path = repo_root / BUNDLE / "receipts.csv"
    receipts = read_rows(receipts_path, "key")
    receipts_sha = sha256(receipts_path.read_bytes()).hexdigest()
    cache_root = repo_root / CACHE
    pmel, ncei = (snapshot(key, receipts, cache_root) for key in ("pmel", "dart"))
    pmel_entries = pmel_index_entries(pmel.document or "", pmel.url) + index_entries(
        pmel.document or "", pmel.url
    )
    ncei_entries = ncei_index_entries(ncei.document or "", ncei.url)
    coverage_sha = sha256(coverage_path.read_bytes()).hexdigest()
    recovery_sha = sha256(recovery_path.read_bytes()).hexdigest()
    rows: list[dict[str, str]] = []
    for event_id, event in coverage.items():
        prior = recovery[event_id]
        if (event["origin_utc"], event["label"]) != (prior["origin_utc"], prior["label"]):
            raise ValueError(f"Coverage/recovery identity mismatch: {event_id}")
        day = datetime.fromisoformat(event["origin_utc"]).date()
        relative = Path(event["archive_path"])
        path = (source_root / relative).resolve()
        if not path.is_relative_to((source_root / "data/raw/ntwc").resolve()):
            raise ValueError(f"NTWC page out of scope: {event_id}")
        digest = sha256(path.read_bytes()).hexdigest()
        if digest != event["archive_sha256"]:
            raise ValueError(f"NTWC page SHA-256 mismatch: {event_id}")
        prior_url = prior["nctr_lead_only"]
        direct = (
            snapshot("pmel" if prior_url == pmel.url else event_id, receipts, cache_root)
            if prior_url
            else Snapshot("")
        )
        if direct.url and direct.url != prior_url:
            raise ValueError(f"Unexpected PMEL direct-page receipt URL: {event_id}")
        candidates = direct_leads(direct.document or "", direct.url)
        direct_status = (
            "no_prior_lead"
            if not prior_url
            else "unavailable"
            if direct.document is None
            else "index_only_not_event_page"
            if direct.key == "pmel"
            else "href_lead_only"
            if candidates
            else "no_time_product_href_in_snapshot"
        )
        rows.append(
            dict(
                event_id=event_id,
                origin_utc=event["origin_utc"],
                label=event["label"],
                component_scope=event["component_scope"],
                date_ambiguity=(
                    "printed_date_day_month_unresolved"
                    if event_id == "usb000sk6k"
                    else "compound_sequence_date_not_attribution"
                    if event["component_scope"] == "compound_unresolved"
                    else "index_window_plus_minus_one_calendar_day_not_identity"
                ),
                ntwc_archive_path=str(relative),
                ntwc_archive_sha256=digest,
                ntwc_status="match_prior_reviewed_page",
                ntwc_source_url=event["source_page_url"],
                ntwc_static_map_url=event["static_map_url"],
                ntwc_static_map_link_status=event["static_map_link_status"],
                coverage_sha256=coverage_sha,
                recovery_sha256=recovery_sha,
                archive_receipts_sha256=receipts_sha,
                **index_screen(pmel, pmel_entries, day, "pmel_index"),
                **index_screen(ncei, ncei_entries, day, "ncei_recent_index"),
                pmel_prior_direct_url=prior_url,
                pmel_direct_status=direct_status,
                pmel_direct_candidate_hrefs=json.dumps(
                    [asdict(lead) for lead in candidates] if direct.key != "pmel" else []
                ),
                **receipt_fields(direct, "pmel_direct"),
                release_status="no_promotion; date and href leads only, not verification",
            )
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True, help="Primary archive checkout")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = audit(args.source_root, ROOT)
    with args.output.open("x", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
