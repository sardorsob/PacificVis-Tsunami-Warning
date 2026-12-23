import csv
from pathlib import Path
from typing import Literal

import numpy as np
import pytest

from analysis.story.bathymetry import REFINEMENT_HASH, BathymetryGrid
from analysis.story.historical_relief import ETOPO_SHA256
from scripts.story import audit_grid_pairs as pairs
from scripts.story.benchmark_bathymetry import Row, write_table
from scripts.story.retain_travel import digest

ORIGINS = {
    "usp0008mdk": "1998-05-03T23:30:21.910Z",
    "usp000d3ka": "2004-09-05T10:07:07.820Z",
    "usp000d3mb": "2004-09-05T14:57:18.610Z",
    "usp000dt25": "2005-06-15T02:50:54.190Z",
    "usp000j3mq": "2011-06-24T03:09:39.470Z",
    "usp000jeag": "2012-02-02T13:34:40.650Z",
    "usc000f40j": "2013-02-08T15:26:38.470Z",
    "us10006jbi": "2016-09-01T16:37:57.300Z",
}


@pytest.fixture
def inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Build retained files with two mock relief snapshots, but real file I/O."""
    fields, manifest = tmp_path / "retained", tmp_path / "fields.csv"
    fields.mkdir()
    events = {
        eid: dict(
            event_id=eid,
            origin_utc=origin,
            longitude="-30",
            latitude="-15",
            gebco_source_row="2",
            gebco_source_col="2",
            etopo_source_row="2",
            etopo_source_col="2",
        )
        for eid, origin in ORIGINS.items()
    }
    monkeypatch.setattr(pairs, "cohort", lambda: events)
    lon = np.arange(-150, 180, 60, dtype=np.float64)
    lat = np.arange(-75, 90, 30, dtype=np.float64)
    elevation = np.full((6, 6), -100.0)
    elevation[0, 0], elevation[0, 1] = np.nan, 0.0
    grid = BathymetryGrid(lon, lat, elevation)

    def relief(_root: Path, _resolution: int = 2) -> BathymetryGrid:
        return grid

    monkeypatch.setattr(pairs, "load_bathymetry", relief)
    monkeypatch.setattr(pairs, "load_etopo", relief)
    rows: list[Row] = []
    for index, (key, pin) in enumerate((("gebco", REFINEMENT_HASH), ("etopo", ETOPO_SHA256))):
        axes = fields / f"{key}.npz"
        np.savez(axes, lon=lon, lat=lat, wet=elevation < 0, nodata=np.isnan(elevation))
        for i, (eid, origin) in enumerate(ORIGINS.items()):
            path = fields / f"{eid}-{key}.npy"
            field = np.full((6, 6), np.inf)
            field[2, 2], field[2, 3] = 0.0, float(1 + index * 8 + i)
            np.save(path, field, allow_pickle=False)
            rows.append(
                dict(
                    event_id=eid,
                    grid=key,
                    origin_utc=origin,
                    longitude=-30.0,
                    latitude=-15.0,
                    cell_lon=-30.0,
                    cell_lat=-15.0,
                    offset_m=0.0,
                    elevation_m=-100.0,
                    finite=2,
                    cells=36,
                    grid_sha256=pin,
                    axes_sha256=digest(axes),
                    seconds_sha256=digest(path),
                )
            )
    write_table(manifest, rows)
    monkeypatch.setattr(pairs, "FIELD_RECEIPTS", manifest)
    monkeypatch.setattr(pairs, "FIELD_RECEIPTS_SHA256", digest(manifest))
    return fields, manifest


def test_eight_pairs(inputs: tuple[Path, Path]) -> None:
    fields, _ = inputs
    rows = pairs.audit(fields.parent, fields)
    assert {row["event_id"] for row in rows} == ORIGINS.keys()
    assert len(rows) == len({row["seconds_sha256"] for row in rows}) == 16
    assert {(row["event_id"], row["origin_utc"]) for row in rows} == set(ORIGINS.items())
    assert {row["offset_m"] for row in rows} == {0.0}
    assert {row["wet_cells"] for row in rows} == {34}
    assert {row["nodata_cells"] for row in rows} == {1}
    assert {row["probe_count"] for row in rows} == {64_800}


@pytest.mark.parametrize("damage", ["swapped", "corrupt", "missing", "axes"])
def test_fail_closed(
    inputs: tuple[Path, Path],
    damage: Literal["swapped", "corrupt", "missing", "axes"],
) -> None:
    fields, _ = inputs
    first = fields / "usp000d3ka-etopo.npy"
    second = fields / "usp000d3mb-etopo.npy"
    if damage == "swapped":
        first.write_bytes(second.read_bytes())
    elif damage == "corrupt":
        with first.open("ab") as stream:
            stream.write(b"\x00")
    elif damage == "axes":
        (fields / "etopo.npz").write_bytes(b"not axes")
    else:
        first.unlink()
    with pytest.raises(ValueError, match="usp000d3ka-etopo|etopo.npz"):
        pairs.audit(fields.parent, fields)


@pytest.mark.parametrize("damage", ["duplicate", "missing", "origin", "coordinates"])
def test_reject_bad_receipt_join(
    inputs: tuple[Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    damage: Literal["duplicate", "missing", "origin", "coordinates"],
) -> None:
    fields, manifest = inputs
    with manifest.open(encoding="utf-8", newline="") as stream:
        rows: list[Row] = [dict(row) for row in csv.DictReader(stream)]
    if damage == "duplicate":
        rows.append(rows[0])
    elif damage == "missing":
        rows.pop()
    elif damage == "origin":
        rows[1]["origin_utc"], rows[2]["origin_utc"] = rows[2]["origin_utc"], rows[1]["origin_utc"]
    else:
        rows[1]["longitude"] = -31.0
    manifest.unlink()
    write_table(manifest, rows)
    monkeypatch.setattr(pairs, "FIELD_RECEIPTS_SHA256", digest(manifest))
    with pytest.raises(ValueError, match="duplicate|incomplete|origin|coordinates"):
        pairs.audit(fields.parent, fields)
