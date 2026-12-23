"""Collect the complete D-037 run without copying or granting access to any binary."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from analysis.story.bathymetry import FloatArray
from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.export_grid_pairs import HEIGHT, RECORD, WIDTH
from scripts.story.grid_scenarios import LOCAL_ROOT, SCALE_HOLDS, candidates
from scripts.story.retain_travel import digest
from scripts.story.travel_probes import probe_axes


def matched_means(values: dict[str, FloatArray], area: FloatArray) -> Row:
    """Measure all three contrasts on the same finite geographic strata."""
    common = np.isfinite(values["etopo"])
    for sample in values.values():
        common &= np.isfinite(sample)
    weights = area[common]
    if not weights.size:
        raise ValueError("No shared finite support")
    out: Row = dict(common_count=weights.size, common_area_km2=float(weights.sum()))
    base = values["etopo"][common]
    for pair, key in (("product", "gebco"), ("scale", "scale"), ("source", "source")):
        out[pair + "_min"] = float(
            np.average(abs(values[key][common] - base), weights=weights) / 60
        )
    return out


def check_file(path: Path, meta: dict[str, str], size: int | None = None) -> None:
    """Require the exact local regular file independently of receipt path strings."""
    if (
        path.name != meta["file"]
        or path.is_symlink()
        or not path.is_file()
        or (size is not None and path.stat().st_size != size)
        or digest(path) != meta["sha256"]
    ):
        raise ValueError(f"Receipt mismatch: {path.name}")


def collect(run: Path, summary: Path | None = None) -> None:
    """Bind catalog identities, field and payload hashes, and all three dispositions."""
    run = run.resolve()
    if not run.is_relative_to(LOCAL_ROOT):
        raise ValueError("Expected an ignored grid-scenarios-v1 run")
    coverage: list[Row] = []
    events: list[dict[str, object]] = []
    fields: list[Row] = []
    matched: list[Row] = []
    lon, lat, area = probe_axes()
    size = WIDTH * HEIGHT * RECORD.itemsize
    for eid, case in sorted(candidates().items()):
        folder = run / eid
        path = folder / "index.json"
        if folder.is_symlink() or path.is_symlink():
            raise ValueError(f"Unexpected link: {eid}")
        index = json.loads(path.read_text(encoding="utf-8"))
        catalog = case.event
        expected = {"product": "gebco", "source": "source"}
        if eid not in SCALE_HOLDS:
            expected["scale"] = "scale"
        if (
            index["event"]
            != dict(
                id=eid,
                origin_utc=catalog["origin_time_utc"],
                latitude=catalog["latitude"],
                longitude=catalog["longitude"],
            )
            or index["cohort"] != case.cohort
            or (index["width"], index["height"], index["record"]["stride_bytes"])
            != (WIDTH, HEIGHT, RECORD.itemsize)
            or index["pairs"].keys() != expected.keys()
            or index["fields"].keys() != {"etopo", *expected.values()}
            or index["exclusions"]
            != ({"scale": "source_block_mixed"} if eid in SCALE_HOLDS else {})
        ):
            raise ValueError(f"Unexpected scenario: {eid}")
        table = folder / "coverage.csv"
        check_file(table, index["coverage"])
        rows = list(csv.DictReader(table.read_text(encoding="utf-8").splitlines()))
        if [row["pair"] for row in rows] != ["product", "scale", "source"]:
            raise ValueError(f"Incomplete dispositions: {eid}")
        pairs: dict[str, dict[str, str | int]] = {}
        for row in rows:
            kind = row["pair"]
            if row["event_id"] != eid or row["status"] != (
                "supported" if kind in expected else "held"
            ):
                raise ValueError(f"Wrong disposition: {eid}/{kind}")
            coverage.append(dict(row))
            if kind not in expected:
                if row["reason"] != index["exclusions"][kind]:
                    raise ValueError(f"Wrong exclusion: {eid}/{kind}")
                continue
            pair = index["pairs"][kind]
            if (
                pair["a_field"] != "etopo"
                or pair["b_field"] != expected[kind]
                or pair["byte_length"] != size
                or sum(pair["state_counts"].values()) != WIDTH * HEIGHT
                or any(
                    int(row["display_" + name]) != count
                    for name, count in pair["state_counts"].items()
                )
                or not 0 < int(row["display_valid"]) == pair["state_counts"]["valid"]
            ):
                raise ValueError(f"Invalid pair: {eid}/{kind}")
            check_file(folder / f"{eid}.{kind}.bin", pair, size)
            pairs[kind] = {key: pair[key] for key in ("file", "byte_length", "sha256")}
        events.append(dict(id=eid, pairs=pairs))
        probes: dict[str, FloatArray] = {}
        for key, field in sorted(index["fields"].items()):
            check_file(folder / f"{key}.npy", field)
            if eid not in SCALE_HOLDS:
                seconds: FloatArray = np.load(
                    folder / f"{key}.npy", mmap_mode="r", allow_pickle=False
                )
                ny, nx = seconds.shape
                y = ((lat + 90) * ny / 180).astype(int)
                x = ((lon + 180) * nx / 360).astype(int)
                probes[key] = seconds[np.ix_(y, x)].ravel()
            fields.append(
                dict(
                    event_id=eid,
                    cohort=case.cohort,
                    origin_utc=catalog["origin_time_utc"],
                    catalog_lat=catalog["latitude"],
                    catalog_lon=catalog["longitude"],
                    field=key,
                    **field["seed"],
                    finite=field["finite"],
                    input_product_sha256=field["grid_sha256"],
                    field_sha256=field["sha256"],
                    receipt_sha256=digest(path),
                )
            )
        if probes:
            matched.append({"event_id": eid, **matched_means(probes, area)})
    summary = summary or run / "summary"
    if summary.resolve().parent != run or summary.is_symlink():
        raise ValueError("Expected a fresh summary directly beneath the run")
    summary.mkdir()
    write_table(summary / "coverage.csv", coverage)
    write_table(summary / "fields.csv", fields)
    write_table(summary / "matched.csv", matched)
    manifest = dict(
        schema_version=1, width=WIDTH, height=HEIGHT, stride_bytes=RECORD.itemsize, events=events
    )
    with (summary / "index.json").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--summary", type=Path, help="Fresh child directory (default: RUN/summary)")
    args = parser.parse_args()
    collect(args.run, args.summary)
