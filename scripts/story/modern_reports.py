"""Collect NOAA catalog rows separately from modeled arrivals and raw waveforms."""

import json
import subprocess
import time
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from typing import Any

from scripts.story.modern_catalog import RAW, ROOT, catalog

BASE = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/runups"
DIRECTORY = RAW / "runups"


def page_data(source: str, page: int, path: Path) -> dict[str, Any]:
    url = f"{BASE}?tsunamiEventId={source}&page={page}"
    if path.exists():
        data = path.read_bytes()
    else:
        time.sleep(0.4)
        data = subprocess.run(
            ["curl", "-fsSL", "--max-time", "30", "--retry", "2", url],
            capture_output=True,
            check=True,
        ).stdout
    obj: dict[str, Any] = json.loads(data)
    if obj["page"] != page or not all(
        str(item["tsunamiEventId"]) == source for item in obj["items"]
    ):
        raise ValueError(f"Wrong page for {source}")
    if not path.exists():
        path.write_bytes(data)
    return obj


def complete(row: dict[str, Any], prefix: str) -> bool:
    return all(row.get(prefix + key) is not None for key in ("Day", "Hour", "Min"))


def collect() -> None:
    seen: set[int] = set()
    DIRECTORY.mkdir(exist_ok=True, parents=True)
    for r in sorted(catalog(), key=lambda r: -int(r["reports"])):
        source = r["noaa"]
        rows: list[dict[str, Any]] = []
        pages: dict[str, str] = {}
        page = 1
        while True:
            path = DIRECTORY / f"{source}-{page}.json"
            obj = page_data(source, page, path)
            pages[path.name] = sha256(path.read_bytes()).hexdigest()
            rows.extend(obj["items"])
            if not 1 <= page <= obj["totalPages"] <= int(r["reports"]):
                raise ValueError("Invalid page count")
            if page == obj["totalPages"]:
                break
            page += 1
        if (
            len(rows) != len({item["id"] for item in rows})
            or len(rows) != obj["totalItems"]
            or len(rows) != int(r["reports"])
        ):
            raise ValueError(f"Observation count mismatch for {source}")
        if any(item["id"] in seen for item in rows):
            raise ValueError("Report reused across events")
        seen.update(item["id"] for item in rows)
        print(
            json.dumps(
                dict(
                    event=r["id"],
                    source=source,
                    pages=pages,
                    count=len(rows),
                    arrival_dhm=sum(complete(item, "arr") for item in rows),
                    maximum_dhm=sum(complete(item, "maxWaveArr") for item in rows),
                    missing_coordinates=sum(
                        item.get("latitude") is None or item.get("longitude") is None
                        for item in rows
                    ),
                    doubtful=sum(item["doubtful"] != "n" for item in rows),
                )
            ),
            flush=True,
        )


def verify_reports() -> None:
    expected = (ROOT / "artifacts/eda/story/modern-v1/reports.jsonl").read_text()
    output = StringIO()
    with redirect_stdout(output):
        collect()
    if output.getvalue() != expected:
        raise ValueError("NOAA observations changed. Reconcile before release.")


if __name__ == "__main__":
    verify_reports()
