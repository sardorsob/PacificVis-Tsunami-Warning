"""Collect the complete D-037 run without copying or granting access to any binary."""

import argparse
import csv
import json
from pathlib import Path

from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.export_grid_pairs import HEIGHT, RECORD, WIDTH
from scripts.story.grid_scenarios import LOCAL_ROOT, SCALE_HOLDS, candidates
from scripts.story.retain_travel import digest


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


def collect(run: Path) -> None:
    """Bind catalog identities, field and payload hashes, and all three dispositions."""
    run = run.resolve()
    if not run.is_relative_to(LOCAL_ROOT):
        raise ValueError("Expected an ignored grid-scenarios-v1 run")
    coverage: list[Row] = []
    events: list[dict[str, object]] = []
    fields: list[Row] = []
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
                or not 0 < int(row["display_valid"]) == pair["state_counts"]["valid"]
            ):
                raise ValueError(f"Invalid pair: {eid}/{kind}")
            check_file(folder / f"{eid}.{kind}.bin", pair, size)
            pairs[kind] = {key: pair[key] for key in ("file", "byte_length", "sha256")}
        events.append(dict(id=eid, pairs=pairs))
        for key, field in sorted(index["fields"].items()):
            check_file(folder / f"{key}.npy", field)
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
    summary = run / "summary"
    summary.mkdir()
    write_table(summary / "coverage.csv", coverage)
    write_table(summary / "fields.csv", fields)
    manifest = dict(
        schema_version=1, width=WIDTH, height=HEIGHT, stride_bytes=RECORD.itemsize, events=events
    )
    with (summary / "index.json").open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    collect(parser.parse_args().run)
