"""Bounded NOAA CO-OPS retrieval. Network requires explicit --fetch; never replace captures."""

import argparse
import csv
import re
import time
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
BASE = Path("artifacts/eda/story/pacific-coverage-v1")
OUT = Path("artifacts/eda/story/pacific-observations-v1")
RAW = Path("data/raw/pacific-observations-v1")
PRODUCTS = ("one_minute_water_level", "water_level", "predictions")
type Key = tuple[str, str, datetime]


def seven() -> list[Key]:
    path = ROOT / BASE / "record-qc.csv"
    if (
        sha256(path.read_bytes()).hexdigest()
        != "fc19d7c30784658be3cbc9e855b73610c3d15f74b0f5b9ea922886278ce1e554"
    ):
        raise ValueError("Record audit changed")
    with path.open() as f:
        return [
            (row["event_id"], row["station_id"], datetime.fromisoformat(row["window_start_utc"]))
            for row in csv.DictReader(f)
            if row["app_metrics_match"] == "False"
        ]


def request_url(
    event: str, station: str, start: datetime, product: str, datum: str = "MLLW"
) -> str:
    if not (
        re.fullmatch("[a-z0-9_]+", event)
        and re.fullmatch("[0-9]{7}", station)
        and product in PRODUCTS
        and (datum == "MLLW" or (datum == "STND" and product != "predictions"))
        and start.utcoffset() == timedelta(0)
    ):
        raise ValueError("Unsafe or unsupported request")
    params = dict(
        station=station,
        begin_date=start.strftime("%Y%m%d %H:%M"),
        end_date=(start + timedelta(hours=36)).strftime("%Y%m%d %H:%M"),
        time_zone="gmt",
        units="metric",
        format="json",
        datum=datum,
        product=product,
        application="PacificResearch",
    )
    if product == "predictions":
        params["interval"] = "6"
    return "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?" + urlencode(params)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def fetch(keys: list[Key], products: tuple[str, ...], dest: Path, datum: str = "MLLW") -> None:
    requests = [
        (e, s, p, request_url(e, s, start, p, datum)) for e, s, start in keys for p in products
    ]
    if len(set(requests)) != len(requests) or len(requests) > 180:
        raise ValueError("Duplicate or excessive requests")
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = build_opener(NoRedirect)
    with dest.open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "event_id",
                "station_id",
                "product",
                "url",
                "http_status",
                "checked_utc",
                "path",
                "sha256",
            ]
        )
        for event, station, product, url in requests:
            path = (
                RAW / event / station / (product + ("-STND" if datum == "STND" else "") + ".json")
            )
            target = ROOT / path
            if target.exists():
                raise FileExistsError(target)
            saved = digest = ""
            try:
                with opener.open(Request(url), timeout=12) as response:
                    payload = response.read(1_000_001)
                    status = response.status
                if len(payload) > 1_000_000:
                    raise ValueError("Response exceeds cap")
            except HTTPError as exc:
                status = exc.code
            except OSError:
                status = 0
            else:
                if status == 200:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as raw:
                        raw.write(payload)
                    saved = str(path)
                    digest = sha256(payload).hexdigest()
            w.writerow(
                [event, station, product, url, status, datetime.now(UTC).isoformat(), saved, digest]
            )
            f.flush()
            print(event, station, product, status, flush=True)
            if status in (403, 429):
                raise RuntimeError("Provider restricted access")
            time.sleep(0.7)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true", required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--predictions", action="store_true")
    mode.add_argument("--station-datum", action="store_true")
    args = p.parse_args()
    if args.station_datum:
        fetch(seven(), PRODUCTS[:2], ROOT / OUT / "datum-receipts.csv", "STND")
    elif args.predictions:
        fetch(seven(), PRODUCTS[2:], ROOT / OUT / "prediction-receipts.csv")
    else:
        fetch(seven(), PRODUCTS[:2], ROOT / OUT / "seven-receipts.csv")
