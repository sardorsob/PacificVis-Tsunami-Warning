"""Audit public IH-Tsusy catalog and native TTT grids; no release or atlas assets."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import time
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol, cast
from urllib.parse import quote
from zoneinfo import ZoneInfo

import h5py  # pyright: ignore[reportMissingTypeStubs]
import numpy as np
from numpy.typing import ArrayLike, NDArray

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/ih-tsusy-v1"
STORY = ROOT / "artifacts/eda/story"
CATALOG = "https://apitsunami.ihcantabria.com/v1/public/earthquakes?"
FILES = "https://ihthredds.ihcantabria.com/thredds/fileServer/tsunamis/"
PIN = "5d87bfa501e0040ba78e7f2c08e2f90d9a83a24f4294d0f388d215e60ea0b834"
MADRID = ZoneInfo("Europe/Madrid")
SHING = {"usp000d3ka", "usp000d3mb"}
GRID_SHAPE = (2700, 1165)
STEP = 8 / 60

type FloatArray = NDArray[np.float64]
type Receipt = dict[str, str | int | float]


class _Scale(Protocol):
    name: str


class _Dataset(Protocol):
    """Typed boundary for the h5py dataset interface used by the screen."""

    name: str
    shape: tuple[int, ...]
    dims: Sequence[Sequence[_Scale]]
    attrs: Mapping[str, object]

    def __getitem__(self, index: slice) -> object: ...


def _dataset(file: h5py.File, name: str) -> _Dataset:
    node = file[name]
    if not isinstance(node, h5py.Dataset):
        raise ValueError(f"not a grid dataset: {name}")
    return cast(_Dataset, node)


def _numeric(value: object) -> FloatArray:
    return np.asarray(cast(ArrayLike, value), dtype=np.float64)


def _attribute(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("ascii")
    if isinstance(value, str):
        return value
    raise ValueError("non-text grid attribute")


def _local_origin(event: Mapping[str, str]) -> datetime:
    origin = datetime.fromisoformat(event["origin_utc"])
    if origin.utcoffset() != timedelta(0):
        raise ValueError("event origin must be explicit UTC")
    return origin.astimezone(MADRID)


def catalog_row(
    event: Mapping[str, str], records: Sequence[Mapping[str, object]]
) -> tuple[str, str]:
    """Identify one exact catalog event and verify its native grid path."""
    eid = event["event_id"]
    matches = [r for r in records if r.get("usgsId") == eid]
    if len(matches) != 1:
        return ("ambiguous" if matches else "no_exact_id"), ""
    row = matches[0]
    # Empirical local-time consistency check only; not a model time-zero definition.
    timestamp = row.get("usgsDateTime")
    if not isinstance(timestamp, str):
        return "clock_hold", ""
    stamp = datetime.fromisoformat(timestamp)
    if stamp != _local_origin(event).replace(tzinfo=None):
        return "clock_hold", ""
    path = row.get("tsusyStepsPath")
    if not path or row.get("tsusyExecuted") is not True:
        return "no_path", ""
    if not isinstance(path, str) or not re.fullmatch(
        r"[\w,.()'‘? -]+_" + re.escape(eid) + "/output/IHTsusyTTT_" + re.escape(eid) + r"\.nc", path
    ):
        return "path_hold", ""
    # Exact THREDDS catalog names: the API replaces U+F03F with '?'.
    if eid in SHING:
        path = path.replace("Shing?,_Japan_", "Shing\uf03f,_Japan_")
    return "candidate", FILES + quote(path, safe="/,()")


def support(a: FloatArray) -> tuple[int, float, list[int]]:
    """Count finite nonnegative cells and bracketed levels without bridging gaps."""
    if a.ndim != 2:
        raise ValueError("expected a two-dimensional grid")
    valid = np.isfinite(a) & (a >= 0)
    if not valid.any():
        raise ValueError("no nonnegative finite cells")
    # Integer levels bracketed along a valid edge. Never bridge the grid seam or a hole.
    levels: set[int] = set()
    for u, v, mask in [
        (a[1:], a[:-1], valid[1:] & valid[:-1]),
        (a[:, 1:], a[:, :-1], valid[:, 1:] & valid[:, :-1]),
    ]:
        left, right = u[mask], v[mask]
        lo, hi = np.floor(np.minimum(left, right)), np.floor(np.maximum(left, right))
        change = lo < hi
        for x, y in zip(lo[change], hi[change], strict=True):
            levels.update(range(int(x) + 1, min(30, int(y)) + 1))
    return int(valid.sum()), float(a[valid].max()), sorted(levels)


def inspect_grid(data: bytes) -> Receipt:
    """Inspect native geometry and support without assigning undocumented time units."""
    with h5py.File(io.BytesIO(data), "r") as file:
        q, lon, lat = (_dataset(file, key) for key in ("TTT", "longitude", "latitude"))
        if q.shape != GRID_SHAPE or len(q.dims) != 2:
            raise ValueError("grid registration")
        x, y = _numeric(lon[:]), _numeric(lat[:])
        if x.shape != (GRID_SHAPE[0],) or y.shape != (GRID_SHAPE[1],):
            raise ValueError("grid registration")
        west = float(x[0])
        if not (-360 <= west <= 360 and abs(west * 7.5 - round(west * 7.5)) < 1e-5):
            raise ValueError("off-register longitude")
        for i, (coord, values, unit, start) in enumerate(
            ((lon, x, "degrees_east", west), (lat, y, "degrees_north", -77.6))
        ):
            if (
                len(q.dims[i]) != 1
                or q.dims[i][0].name != coord.name
                or _attribute(coord.attrs.get("units")) != unit
                or not np.allclose(
                    values, start + np.arange(GRID_SHAPE[i]) * STEP, atol=1e-6, rtol=0
                )
            ):
                raise ValueError("grid registration")
        fill = _numeric(q.attrs["_FillValue"])
        if (
            fill.size != 1
            or not np.isnan(fill).all()
            or "scale_factor" in q.attrs
            or "add_offset" in q.attrs
        ):
            raise ValueError("grid fill")
        n, maximum, levels = support(_numeric(q[:]))
        return dict(
            finite_nonnegative=n,
            max_value=round(maximum, 6),
            west=round(west, 7),
            bracketed_levels=" ".join(map(str, levels)),
            units=_attribute(q.attrs.get("units", "absent")),
        )


def read(path: Path, url: str, limit: int, fetch: bool) -> bytes:
    """Read a retained receipt, fetching only when explicitly requested."""
    if not path.exists() and fetch:
        time.sleep(0.4)
        data = subprocess.run(
            [
                "curl",
                "--fail",
                "--silent",
                "--show-error",
                "--max-time",
                "45",
                "--proto",
                "=https",
                "--max-filesize",
                str(limit),
                url,
            ],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
        if len(data) > limit or not data:
            raise ValueError("response")
        if path.suffix == ".nc":
            if not data.startswith(b"\x89HDF"):
                raise ValueError("not HDF")
        elif not isinstance(json.loads(data), list):
            raise ValueError("not catalog")
        with path.open("xb") as out:
            out.write(data)
    if not 0 < path.stat().st_size <= limit:
        raise ValueError("receipt size outside bounds")
    return path.read_bytes()


def screen(event: Mapping[str, str], fetch: bool) -> Receipt:
    """Record source receipts and hold unverifiable grids off the app."""
    eid = event["event_id"]
    if not re.fullmatch(r"[a-z0-9_]+", eid):
        raise ValueError("unexpected event ID")
    day = _local_origin(event).date()
    url = f"{CATALOG}date-ini={day}&date-end={day + timedelta(days=1)}"
    catalog = RAW / f"{day}.json"
    row: Receipt = dict(event_id=eid, catalog_url=url, display_allowed="false")
    try:
        data = read(catalog, url, 2_000_000, fetch)
        row.update(
            catalog_file=catalog.name,
            catalog_sha256=hashlib.sha256(data).hexdigest(),
            catalog_size=len(data),
        )
        state, grid = catalog_row(event, json.loads(data))
        row.update(status=state, grid_url=grid)
        if grid:
            if eid in SHING and "Shing%EF%80%BF," in grid:
                # Previously checked exact paths. Do not retry or substitute a nearby event.
                row.update(
                    status="unavailable",
                    api_grid_url=grid.replace("Shing%EF%80%BF,", "Shing%3F,"),
                    error="encoded API path HTTP 404; exact THREDDS catalog path HTTP 400",
                )
                return row
            path = RAW / f"{eid}.nc"
            data = read(path, grid, 20_000_000, fetch)
            row.update(
                grid_file=path.name, grid_sha256=hashlib.sha256(data).hexdigest(), size=len(data)
            )
            row.update(inspect_grid(data))
            row["status"] = "native_research_only"
    except (
        subprocess.CalledProcessError,
        OSError,
        ValueError,
        IndexError,
        KeyError,
        TypeError,
    ) as err:
        row.update(status="hold", error=f"{type(err).__name__} {getattr(err, 'code', '')}".strip())
    return row


def main() -> None:
    """Screen the pinned review cohort and write a fresh deterministic CSV."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = (STORY / "replay-coverage-v1/events.csv").read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("unreviewed cohort")
    if args.fetch:
        RAW.mkdir(parents=True, exist_ok=True)
    rows: list[Receipt] = []
    for event in csv.DictReader(io.StringIO(data.decode("utf-8"))):
        row = screen(event, args.fetch)
        rows.append(row)
        print(row["event_id"], row["status"], row.get("error", ""), flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8", newline="") as out:
        w = csv.DictWriter(
            out, fieldnames=sorted({key for row in rows for key in row}), lineterminator="\n"
        )
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
