"""Find offshore evidence beyond strict inventory dates, without assigning deployments."""

import argparse
import csv
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from scripts.story.audit_pacific_dart import DART_CACHE, DART_RECEIPTS, INDEX_SHA
from scripts.story.audit_pacific_residuals import write_table
from scripts.story.resolve_dart_windows import (
    NEW_CACHE,
    NEW_RECEIPTS,
    parse_capture,
    summarize_window,
)
from scripts.story.screen_pacific_archives import read_rows
from scripts.story.screen_pacific_observations import Row, checked_bytes

BASE = NEW_RECEIPTS.parent
ARCHIVES = BASE.parent / "pacific-coverage-v1/archives.csv"
PREFIXES = ("21", "32", "43", "46", "51", "52", "54", "55")


def outside(
    index: set[str], years: dict[str, str], prior: set[tuple[str, str]]
) -> dict[str, list[str]]:
    extra: dict[str, list[str]] = defaultdict(list)
    for name in sorted(index):
        if name.startswith(PREFIXES):
            for event, year in years.items():
                if name[6:10] == year and (event, name) not in prior:
                    extra[name].append(event)
    return dict(extra)


def named_codes(page: str) -> set[str]:
    return {
        code
        for code in re.findall(r"\b[0-9]{5}\b", re.sub(r"<[^>]*>", " ", page))
        if code.startswith(PREFIXES)
    }


def run(dest: Path) -> None:
    events = read_rows(ARCHIVES, "event_id")
    with (BASE / "offshore.csv").open() as stream:
        prior = {
            (x["event_id"], x["station_year_filename"]): x
            for x in csv.DictReader(stream)
            if x["canonical_event_file_row"] == "True"
        }
    index = checked_bytes(Path("."), str(DART_CACHE / "index.html"), INDEX_SHA).decode()
    years = {e: x["origin_utc"][:4] for e, x in events.items()}
    extra = outside(set(re.findall(r'href="(\d{5}t\d{4}\.txt\.gz)"', index)), years, set(prior))
    sources = {
        f: (cache, row)
        for cache, log in [
            (DART_CACHE, DART_RECEIPTS),
            (NEW_CACHE, NEW_RECEIPTS),
            (NEW_CACHE.parent / "additional", BASE / "additional-receipts.csv"),
        ]
        for f, row in read_rows(log, "filename").items()
    }
    if len(events) != 41 or len(prior) != 885 or len(sources) != 450:
        raise ValueError("Unexpected frozen inventory")
    results: list[Row] = []
    counts = {key: int(row["usable_unambiguous_timestamps"] or 0) for key, row in prior.items()}

    for name, group in extra.items():
        cache, receipt = sources[name]
        status, error, rows, excluded = parse_capture(Path("."), cache, name, receipt)
        if rows is None:
            raise ValueError(f"{name}: {status} {error}")
        for event in group:
            origin = datetime.fromisoformat(events[event]["origin_utc"])
            start, stop = origin - timedelta(hours=6), origin + timedelta(hours=30)
            if start.year != stop.year:
                raise ValueError("Year boundary")
            window = summarize_window([a for a in rows if start <= a[0] < stop], start, stop)
            counts[event, name] = int(str(window["usable_unambiguous_timestamps"]))
            results.append(
                dict(
                    event_id=event,
                    station_year_filename=name,
                    sha256=receipt["sha256"],
                    off_year_rows=sum(excluded.values()),
                    **window,
                )
            )
    links: list[Row] = []
    for e, x in events.items():
        path = x["pmel_direct_cache_path"]
        if not path.endswith("/" + e + ".html"):
            continue
        page = checked_bytes(Path("."), path, x["pmel_direct_sha256"]).decode(errors="replace")
        for code in sorted(named_codes(page)):
            name = code + "t" + years[e] + ".txt.gz"
            links.append(
                dict(
                    event_id=e,
                    station_year_filename=name,
                    source=x["pmel_direct_url"],
                    source_sha256=x["pmel_direct_sha256"],
                    strict_inventory=(e, name) in prior,
                    usable_timestamps=counts.get((e, name)),
                    role="page mention only; not a reviewed onset",
                )
            )
    dest.mkdir(exist_ok=True, parents=True)
    write_table(dest / "additional.csv", results)
    write_table(dest / "mentions.csv", links)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    run(parser.parse_args().output_dir)
