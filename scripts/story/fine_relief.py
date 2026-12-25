"""Read the pinned GMT GEBCO 2025 2′ pixel tiles for independent sensitivity tests."""

import json
from io import BytesIO

import numpy as np
from PIL import Image

from analysis.story.bathymetry import BathymetryGrid, FloatArray
from scripts.story.preview_tsusy import verified
from scripts.story.retain_travel import ROOT, STORY

FINE_PIN = "26374835fdce2b4707a084335874ab9c19c7b71900d61f10410351e7f34474bf"
TILES = ROOT / "data/raw/gebco/earth_gebco_02m_p"
MANIFEST = STORY / "fine-relief-v1/tiles.json"


def decode_tile(data: bytes) -> FloatArray:
    """Check signed 16-bit precision in both JP2 headers before Pillow's offset conversion."""
    if data[data.index(b"ihdr") + 14] != 143 or data[data.index(b"\xff\x51") + 40] != 143:
        raise ValueError("Expected signed 16-bit GEBCO data")
    with Image.open(BytesIO(data)) as image:
        if image.format != "JPEG2000" or image.mode != "I;16" or image.size != (1800, 1800):
            raise ValueError("Unexpected GEBCO tile format")
        z = np.asarray(image, dtype=np.float64)[::-1] - 32768
    if np.any((z < -12000) | (z > 9000)):
        raise ValueError("Unexpected fill or elevation outside physical bounds")
    return z


def load_fine() -> BathymetryGrid:
    """Mosaic 60° tiles by southwest corner, ascending latitude and periodic longitude."""
    pins: dict[str, str] = json.loads(verified(MANIFEST, FINE_PIN))["sha256"]
    z = np.empty((5400, 10800), dtype=np.float64)
    for row, lat in enumerate(("S90", "S30", "N30")):
        for col, lon in enumerate(("W180", "W120", "W060", "E000", "E060", "E120")):
            name = f"{lat}{lon}.earth_gebco_02m_p.jp2"
            y, x = 1800 * row, 1800 * col
            z[y : y + 1800, x : x + 1800] = decode_tile(verified(TILES / name, pins.pop(name)))
    if pins:
        raise ValueError("Unexpected extra tiles")
    return BathymetryGrid(
        -180 + (np.arange(10800) + 0.5) / 30, -90 + (np.arange(5400) + 0.5) / 30, z
    )
