"""Pinned relief archive and no-relocation Torres closure contracts."""

from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from analysis.story import historical_relief
from analysis.story.bathymetry import BathymetryGrid
from analysis.story.historical_relief import (
    ETOPO_PATH,
    close_torres,
    corridor_audit,
    load_etopo,
)


def corridor() -> BathymetryGrid:
    """One wet band with a cap north and south, on the original diagnostic boxes."""
    lon = 139 + (np.arange(36) + 0.5) / 6
    lat = -13 + (np.arange(36) + 0.5) / 6
    elevation = np.full((len(lat), len(lon)), -10.0)
    elevation[(lat < -12) | (lat >= -8), :] = 30.0
    return BathymetryGrid(lon, lat, elevation)


def test_closure_changes_only_wet_band_in_first_column_east() -> None:
    grid = corridor()
    col = int(np.flatnonzero(grid.lon > 142.5)[0])
    grid.elevation_m[7, col] = np.nan
    grid.elevation_m[8, col] = 3
    before = grid.elevation_m.copy()
    closed = close_torres(grid)
    expected = before.copy()
    selected = (grid.lat >= -12) & (grid.lat < -8) & (before[:, col] < 0)
    expected[selected, col] = 0
    np.testing.assert_array_equal(closed.elevation_m, expected)
    np.testing.assert_array_equal(grid.elevation_m, before)
    rows = corridor_audit(grid, closed, 10)
    assert {row["extent"] for row in rows} == {"narrow", "wide"}
    assert all(row["native_four_connected"] and not row["closed_four_connected"] for row in rows)
    assert all(row["native_bottleneck_depth_m"] == 10 for row in rows)


def test_already_blocked_corridor_is_not_attributed_to_intervention() -> None:
    grid = corridor()
    col = int(np.flatnonzero(grid.lon > 142.5)[0])
    grid.elevation_m[:, col] = 0
    closed = close_torres(grid)
    rows = corridor_audit(grid, closed, 10)
    assert all(row["connectivity_state"] == "native_already_blocked" for row in rows)
    assert all(row["wet_cells_changed_total"] == 0 for row in rows)


def test_missing_land_cap_and_off_column_changes_are_rejected() -> None:
    grid = corridor()
    col = int(np.flatnonzero(grid.lon > 142.5)[0])
    south = int(np.searchsorted(grid.lat, -12))
    grid.elevation_m[south - 1, col] = -2
    with pytest.raises(ValueError, match="caps"):
        close_torres(grid)
    grid.elevation_m[south - 1, col] = 2
    closed = close_torres(grid)
    closed.elevation_m[south, col - 1] = 0
    with pytest.raises(ValueError, match="outside the intervention column"):
        corridor_audit(grid, closed, 10)


def test_hash_mismatch_blocks_archive_read(tmp_path: Path) -> None:
    archive = tmp_path / ETOPO_PATH
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"not the pinned data")
    with pytest.raises(ValueError, match="SHA-256"):
        load_etopo(tmp_path)


def test_extra_archive_member_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / ETOPO_PATH
    path.parent.mkdir(parents=True)
    with ZipFile(path, "w") as archive:
        archive.writestr(f"{path.stem}.hdr", "")
        archive.writestr(f"{path.stem}.bin", "")
        archive.writestr("../surprise", "not a grid member")
    monkeypatch.setattr(historical_relief, "ETOPO_SHA256", sha256(path.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="members"):
        load_etopo(tmp_path)
    assert not (path.parent.parent / "surprise").exists()
